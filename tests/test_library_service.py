"""Real disposable SQL workers under a socket-free, bounded-polling test loop."""

import asyncio
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_receipts import ORDER_IDS
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_service import LibraryService
from tests.test_animation_player import SocketFreeTestLoop


class LibraryServiceTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_startup_upgrade_keeps_worker_admission_closed_until_cutover(self):
        from custom_components.vestahome import note_library_upgrade

        path = self.path.parent / "vestahome" / self.path.name
        previous = InstallationRepository(path, connected_fresh=True)
        await self.run_worker(previous.validate_startup)
        repository = InstallationRepository(path, connected_fresh=True, upgrade_on_start=True)
        service = LibraryService(repository, self.run_worker)
        self.addAsyncCleanup(service.async_close)
        entered, release = threading.Event(), threading.Event()

        def hold_cutover(phase):
            if phase == "cutover_before_replace":
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("synthetic release timeout")

        with patch.object(note_library_upgrade, "_phase", side_effect=hold_cutover):
            startup = asyncio.create_task(service.async_start())
            try:
                async with asyncio.timeout(3):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                self.assertEqual(service.state, "starting")
                with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
                    await service.async_page_items()
            finally:
                release.set()
                await startup
        self.assertEqual(service.state, "ready")
        self.assertEqual(await self.run_worker(repository.database.header_version), 10)

    async def test_storage_diagnostics_use_the_retained_reader_and_respect_backup_admission(self):
        await self.service.async_start()
        result = await self.service.async_storage_diagnostics()
        self.assertEqual(result["boards"], (0, 0))
        self.assertIsNone(result["attribution"]["used"])
        await self.service.async_pause_for_backup()
        with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
            await self.service.async_storage_diagnostics()

    async def test_native_projection_refusal_does_not_poison_storage_or_weaken_integrity(self):
        from custom_components.vestahome.native_read import NativeRead

        await self.service.async_start()
        self.service._schedules = NS(snapshot=lambda: dict(state="ready", entries=[]))
        owner = NS(service=self.service, _stop_task=None, connected_schedules=None)
        reader = NativeRead(NS(data={"vestahome_library": owner}))

        def invalid_projection(_rows, _targets):
            raise ValueError("Private synthetic projection input")

        with self.assertRaisesRegex(LibraryError, "native_projection_unavailable"):
            await reader.schedules(invalid_projection)
        self.assertEqual(self.service.state, "ready")
        self.assertEqual(
            (await self.service._read(self.store.validate_startup)).collection_id,
            self.service._startup_collection,
        )
        self.service._schedules.snapshot = lambda: dict(state="unavailable")
        with self.assertRaisesRegex(LibraryError, "native_metadata_unavailable"):
            await reader.schedules()
        self.assertEqual(self.service.state, "ready")

        def corrupt_snapshot():
            raise LibraryStorageError("invalid_library_store")

        self.service._schedules.snapshot = corrupt_snapshot
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            await reader.schedules()
        self.assertEqual(
            self.service.state, "failed", "Storage integrity failures must still close admission."
        )

    async def test_storage_refusal_diagnostics_are_closed_and_keep_the_original_failure(self):
        await self.service.async_start()

        def refused():
            raise LibraryStorageError("Private synthetic error input")

        with self.assertLogs("custom_components.vestahome.library_service", level="ERROR") as logs:
            with self.assertRaises(LibraryStorageError):
                await self.service._read(refused)
        self.assertEqual(self.service.state, "failed")
        self.assertIn("phase=ready reason=other", logs.output[0])
        self.assertNotIn("Private synthetic", "\n".join(logs.output))
        await self.service.async_start()

        def attribution_refused():
            raise LibraryStorageError("attribution_unavailable")

        with self.assertLogs("custom_components.vestahome.library_service", level="ERROR") as known:
            with self.assertRaisesRegex(LibraryStorageError, "attribution_unavailable"):
                await self.service._read(attribution_refused)
        self.assertIn("phase=ready reason=attribution_unavailable", known.output[0])
        await self.service.async_start()
        with patch(
            "custom_components.vestahome.library_service._LOGGER.error",
            side_effect=RuntimeError("Synthetic log sink failure"),
        ):
            with self.assertRaises(LibraryStorageError):
                await self.service._read(refused)
        self.assertEqual(self.service.state, "failed")

    async def asyncSetUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "library.sqlite3"
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.calls = 0
        self.threads = []
        self.store = SqliteLibrary(self.path)
        await self.run_worker(lambda: LibraryDatabase(self.path).create())
        self.service = LibraryService(self.store, self.run_worker)
        self.addAsyncCleanup(self.service.async_close)
        self.blank = LogicalMessage.blank()

    async def run_worker(self, call):
        self.calls += 1

        def invoke():
            self.threads.append(threading.get_ident())
            return call()

        future = self.pool.submit(invoke)
        # Test-only polling avoids thread-safe loop wake-up sockets. Production
        # uses the host executor adapter, exercised separately on the HA loop.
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

    def blocking_commit(self, *, failure=False):
        started, release = threading.Event(), threading.Event()

        def block(_connection):
            started.set()
            if not release.wait(2):
                raise RuntimeError("test release timeout")
            if failure:
                raise RuntimeError("Private content must not escape")

        return started, release, patch.object(self.store, "_before_commit", side_effect=block)

    async def prepare_create(self):
        return await self.service.async_prepare("create", "Candle", SAVED_CATEGORY_ID, self.blank)

    async def test_wire_parse_and_reply_stay_on_retained_worker_after_cancellation(self):
        from custom_components.vestahome import library_wire

        await self.service.async_start()
        main_thread = threading.get_ident()
        observed = []
        original = library_wire.parse

        def parse_on_worker(payload):
            observed.append(threading.get_ident())
            self.assertNotEqual(threading.get_ident(), main_thread)
            return original(payload)

        values = {
            "name": "Candle",
            "category_id": SAVED_CATEGORY_ID,
            "message": json.loads(self.blank.to_json()),
        }
        with patch.object(library_wire, "parse", new=parse_on_worker):
            token = json.loads(
                await self.service.async_request(
                    json.dumps({"op": "prepare", "command": "create", "arguments": values})
                )
            )
            started, release, block = self.blocking_commit()
            with block:
                task = asyncio.create_task(
                    self.service.async_request(
                        json.dumps(
                            {
                                "op": "execute",
                                "token": token,
                                "command": "create",
                                "arguments": values,
                            }
                        )
                    )
                )
                try:
                    await self.wait_thread(started)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                    read = asyncio.create_task(self.service.async_request('{"op":"page_items"}'))
                    await asyncio.sleep(0)
                    self.assertFalse(read.done())
                    read.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await read
                finally:
                    release.set()
                    await asyncio.gather(task, return_exceptions=True)
                    await self.idle()
            result = json.loads(
                await self.service.async_request(json.dumps({"op": "reconcile", "token": token}))
            )
            self.assertEqual(result["status"], "committed")
            self.assertEqual(len(observed), 3)
            with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
                await self.service.async_request('{"op": "get", "op":"other"}')
            self.assertEqual(self.service.state, "ready")

    async def execute_create(self, token):
        return await self.service.async_execute(
            token, "create", "Candle", SAVED_CATEGORY_ID, self.blank
        )

    async def test_start_gates_operations_and_all_io_runs_on_worker(self):
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            await self.service.async_page_items()
        await self.service.async_start()
        token = await self.prepare_create()
        result = await self.execute_create(token)
        self.assertEqual(await self.service.async_reconcile(token), result)
        item = await self.service.async_get(result.references[0][0])
        self.assertEqual(item.message, self.blank)
        self.assertEqual(len((await self.service.async_page_items()).entries), 1)
        self.assertEqual((await self.service.async_page_categories()).entries[0].name, "Saved")
        self.assertTrue(all(identity != threading.get_ident() for identity in self.threads))
        await self.service.async_close()
        await self.service.async_close()
        with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
            await self.service.async_start()

    async def test_complete_five_thousand_identity_envelope_passes_async_admission(self):
        await self.service.async_start()
        identities = [str(UUID(int=index + 1)) for index in range(ORDER_IDS)]
        token = await self.service.async_prepare("reorder_items", SAVED_CATEGORY_ID, identities, 0)
        self.assertIsNone(await self.service.async_reconcile(token))
        self.assertEqual((await self.service.async_page_items()).generation, 0)

    async def test_cancelled_caller_keeps_gate_and_committed_receipt(self):
        await self.service.async_start()
        token = await self.prepare_create()
        started, release, block = self.blocking_commit()
        with block:
            task = asyncio.create_task(self.execute_create(token))
            try:
                await self.wait_thread(started)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                before = self.calls
                attempts = [asyncio.create_task(self.service.async_page_items()) for _ in range(50)]
                await asyncio.sleep(0)
                self.assertEqual(len(self.service._work.pending), 31)
                rejected = [task.exception() for task in attempts if task.done()]
                self.assertEqual(len(rejected), 19)
                self.assertTrue(
                    all(
                        isinstance(error, LibraryStorageError) and error.code == "library_busy"
                        for error in rejected
                    )
                )
                self.assertEqual(self.calls, before)
                for read in attempts:
                    read.cancel()
                await asyncio.gather(*attempts, return_exceptions=True)
                self.assertFalse(self.service._worker.cancelled())
            finally:
                release.set()
                await self.idle()
        result = await self.service.async_reconcile(token)
        self.assertEqual(result.generation, 1)
        self.assertEqual(await self.execute_create(token), result)

    async def test_shutdown_timeout_keeps_admission_closed_until_worker_finishes(self):
        await self.service.async_start()
        token = await self.prepare_create()
        started, release, block = self.blocking_commit()
        with block:
            task = asyncio.create_task(self.execute_create(token))
            try:
                await self.wait_thread(started)
                with self.assertRaisesRegex(LibraryStorageError, "library_shutdown_incomplete"):
                    await self.service.async_close(timeout=0.01)
                self.assertEqual(self.service.state, "closing")
                with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
                    await self.prepare_create()
                self.assertFalse(self.service._worker.done())
            finally:
                release.set()
                await task
                await self.service.async_close()
        self.assertEqual(self.service.state, "closed")
        result = await self.run_worker(lambda: self.store.reconcile(token))
        self.assertEqual(result.generation, 1)

    async def test_cancelled_shutdown_waiter_does_not_cancel_worker(self):
        await self.service.async_start()
        token = await self.prepare_create()
        started, release, block = self.blocking_commit()
        with block:
            task = asyncio.create_task(self.execute_create(token))
            stopping = None
            try:
                await self.wait_thread(started)
                stopping = asyncio.create_task(self.service.async_close())
                await asyncio.sleep(0)
                stopping.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await stopping
                self.assertEqual(self.service.state, "closing")
                self.assertFalse(self.service._worker.cancelled())
            finally:
                release.set()
                await task
                await self.service.async_close()
        self.assertEqual(self.service.state, "closed")

    async def test_detached_worker_failure_is_observed_redacted_and_requires_readmission(self):
        await self.service.async_start()
        token = await self.prepare_create()
        started, release, block = self.blocking_commit(failure=True)
        unhandled = []
        loop = asyncio.get_running_loop()
        previous = loop.get_exception_handler()
        loop.set_exception_handler(lambda _loop, context: unhandled.append(context))
        try:
            with block:
                task = asyncio.create_task(self.execute_create(token))
                try:
                    await self.wait_thread(started)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                finally:
                    release.set()
                    await self.idle()
            self.assertEqual(self.service.state, "failed")
            self.assertEqual(unhandled, [])
            with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
                await self.service.async_reconcile(token)
            await self.service.async_start()
            self.assertIsNone(await self.service.async_reconcile(token))
            self.assertEqual((await self.execute_create(token)).generation, 1)
        finally:
            loop.set_exception_handler(previous)

    async def test_start_failure_preserves_file_and_can_retry_after_external_repair(self):
        with patch.object(
            self.store, "validate_startup", side_effect=LibraryStorageError("invalid_library_store")
        ):
            before = self.path.read_bytes()
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                await self.service.async_start()
            self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.service.state, "failed")
        await self.service.async_start()
        self.assertEqual(self.service.state, "ready")

    async def test_cancelled_start_remains_owned_and_shutdown_can_drain_it(self):
        started, release = threading.Event(), threading.Event()
        original = self.store.validate_startup

        def validate():
            started.set()
            if not release.wait(2):
                raise RuntimeError("test release timeout")
            return original()

        with patch.object(self.store, "validate_startup", side_effect=validate):
            task = asyncio.create_task(self.service.async_start())
            try:
                await self.wait_thread(started)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertEqual(self.service.state, "starting")
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await self.service.async_start()
                with self.assertRaisesRegex(LibraryStorageError, "library_shutdown_incomplete"):
                    await self.service.async_close(timeout=0.01)
            finally:
                release.set()
                await self.service.async_close()
        self.assertEqual(self.service.state, "closed")

    async def test_close_without_start_and_invalid_timeout(self):
        for timeout in (True, 0, -1, 2**10000, float("nan"), float("inf"), "5"):
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_timeout"):
                await self.service.async_close(timeout=timeout)
        await self.service.async_close()
        self.assertEqual(self.service.state, "closed")

    async def test_domain_rejections_do_not_disable_admission(self):
        await self.service.async_start()
        token = await self.service.async_prepare("add_category", "  ")
        with self.assertRaisesRegex(LibraryError, "invalid_library_name"):
            await self.service.async_execute(token, "add_category", "  ")
        self.assertEqual(self.service.state, "ready")
        token = await self.prepare_create()
        await self.execute_create(token)
        duplicate = await self.prepare_create()
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            await self.execute_create(duplicate)
        self.assertEqual(self.service.state, "ready")

    async def test_mutable_order_is_snapshotted_before_executor_admission(self):
        await self.service.async_start()
        token = await self.service.async_prepare("add_category", "Birthday")
        category = (await self.service.async_execute(token, "add_category", "Birthday")).references[
            0
        ][0]
        order = [category, SAVED_CATEGORY_ID]
        prepared = await self.service.async_prepare("reorder_categories", order, 1)
        original = self.run_worker
        entered, release = asyncio.Event(), asyncio.Event()

        async def delayed(call):
            entered.set()
            await release.wait()
            return await original(call)

        self.service._executor = delayed
        task = asyncio.create_task(
            self.service.async_execute(prepared, "reorder_categories", order, 1)
        )
        try:
            await asyncio.wait_for(entered.wait(), 2)
            order.clear()
        finally:
            release.set()
        self.assertEqual((await task).generation, 1)

    async def test_wrong_loop_and_oversized_arguments_fail_before_worker_submission(self):
        await self.service.async_start()
        count = self.calls
        with patch("asyncio.get_running_loop", return_value=object()):
            with self.assertRaisesRegex(LibraryStorageError, "library_wrong_loop"):
                await self.service.async_page_items()
        for argument in ("x" * 321, ["x"] * (ORDER_IDS + 1), {}, 2**10000):
            with self.assertRaises(LibraryError):
                await self.service.async_prepare("add_category", argument)
        self.assertEqual(self.calls, count)

    async def test_caller_detaches_after_actual_commit_and_reconciles_original_receipt(self):
        await self.service.async_start()
        token = await self.prepare_create()
        entered, release = threading.Event(), threading.Event()

        def after_commit():
            entered.set()
            if not release.wait(2):
                raise RuntimeError("synthetic release timeout")

        with patch.object(self.store, "_after_commit", side_effect=after_commit):
            task = asyncio.create_task(self.execute_create(token))
            try:
                await self.wait_thread(entered)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertFalse(self.service._worker.done())
            finally:
                release.set()
                await self.idle()
        self.assertEqual(self.service.state, "ready")
        result = await self.service.async_reconcile(token)
        self.assertEqual(result.generation, 1)
        self.assertEqual(await self.execute_create(token), result)
