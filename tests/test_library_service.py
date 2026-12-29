"""Real disposable SQL workers under a socket-free, bounded-polling test loop."""

import asyncio
import sqlite3
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.connected_library_schema import OPERATION_PRODUCT_VERSION
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_receipts import ORDER_IDS, REQUEST_BYTES
from custom_components.vestahome.library_recent import time_key
from tests import current_library_worker as current
from tests.catalog_fixture import catalog_installation
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class LibraryServiceTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_installed_startup_rejects_retired_headers_with_content_unchanged(self):
        path = self.path.parent / "vestahome" / self.path.name
        repository = catalog_installation(path)
        await self.run_worker(repository.validate_startup)
        self.assertEqual(
            await self.run_worker(repository.database.header_version), OPERATION_PRODUCT_VERSION
        )

        def mark_retired(statement):
            with closing(sqlite3.connect(path)) as database:
                database.execute(statement)

        for statement in (
            "PRAGMA user_version=7",
            "PRAGMA user_version=8",
            "PRAGMA user_version=9",
            "PRAGMA user_version=10",
            "PRAGMA user_version=11",
        ):
            with self.subTest(statement=statement):
                await self.run_worker(lambda statement=statement: mark_retired(statement))
                before = path.read_bytes()
                with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
                    await self.run_worker(repository.validate_startup)
                self.assertEqual(path.read_bytes(), before)
                self.assertFalse(path.parent.with_name(".vestahome-library-upgrades").exists())

    async def test_fresh_connected_board_indexes_cover_product_category_and_recent_reads(self):
        repository = catalog_installation(self.path.parent / "vestahome" / self.path.name)

        def explain():
            repository.validate_startup()
            queries = (
                ("product_item_order", "trashed=0", "rank"),
                ("product_category_order", "trashed=0 AND category_id=?", "rank"),
                ("product_saved_recent", "trashed=0", time_key("captured_utc")),
                ("product_deleted_recent", "trashed=1", time_key("deleted_utc")),
            )
            with closing(repository.database._connect(readonly=True)) as connection:
                for index, scope, sort in queries:
                    args = ("Flagship", SAVED_CATEGORY_ID) if "?" in scope else ("Note",)
                    rows = connection.execute(
                        "EXPLAIN QUERY PLAN SELECT id FROM items WHERE device_type=?"
                        f" AND {scope} AND {sort}<=100 ORDER BY {sort} DESC,id LIMIT 32",
                        args,
                    ).fetchall()
                    with self.subTest(index=index):
                        self.assertTrue(any(index in row[3] for row in rows), rows)
                        self.assertFalse(any("TEMP B-TREE" in row[3] for row in rows), rows)

        await self.run_worker(explain)

    async def test_storage_diagnostics_use_the_retained_reader_and_respect_backup_admission(self):
        await self.start()
        result = await self.service.async_storage_diagnostics()
        self.assertEqual(result["boards"], (0, 0))
        self.assertIsNone(result["attribution"]["used"])
        await self.service.async_pause_for_backup()
        with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
            await self.service.async_storage_diagnostics()

    async def test_native_projection_refusal_does_not_poison_storage_or_weaken_integrity(self):
        from custom_components.vestahome.native_read import NativeRead

        await self.start()
        self.service._schedules = NS(
            read_native_targets=lambda _targets, *, status: dict(state="ready", entries=[])
        )
        owner = NS(service=self.service, _stop_task=None, connected_schedules=None)
        reader = NativeRead(NS(data={"vestahome_library": owner}))

        def invalid_projection(_rows, _targets):
            raise ValueError("Private synthetic projection input")

        with self.assertRaisesRegex(LibraryError, "native_projection_unavailable"):
            await reader.schedules(invalid_projection, active_for={"synthetic"})
        self.assertEqual(self.service.state, "ready")
        self.assertEqual(
            (await self.service._read(self.store.validate_startup)).collection_id,
            self.service._startup_collection,
        )
        self.service._schedules.read_native_targets = lambda _targets, *, status: dict(
            state="unavailable"
        )
        with self.assertRaisesRegex(LibraryError, "native_metadata_unavailable"):
            await reader.schedules(active_for={"synthetic"})
        self.assertEqual(self.service.state, "ready")

        def corrupt_snapshot(_targets, *, status):
            raise LibraryStorageError("invalid_library_store")

        self.service._schedules.read_native_targets = corrupt_snapshot
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            await reader.schedules(active_for={"synthetic"})
        self.assertEqual(
            self.service.state, "failed", "Storage integrity failures must still close admission."
        )

    async def test_storage_refusal_diagnostics_are_closed_and_keep_the_original_failure(self):
        await self.start()

        def refused():
            raise LibraryStorageError("Private synthetic error input")

        with self.assertLogs("custom_components.vestahome.library_service", level="ERROR") as logs:
            with self.assertRaises(LibraryStorageError):
                await self.service._read(refused)
        self.assertEqual(self.service.state, "failed")
        self.assertIn("phase=ready reason=other", logs.output[0])
        self.assertNotIn("Private synthetic", "\n".join(logs.output))
        await self.start()

        def attribution_refused():
            raise LibraryStorageError("attribution_unavailable")

        with self.assertLogs("custom_components.vestahome.library_service", level="ERROR") as known:
            with self.assertRaisesRegex(LibraryStorageError, "attribution_unavailable"):
                await self.service._read(attribution_refused)
        self.assertIn("phase=ready reason=attribution_unavailable", known.output[0])
        await self.start()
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
        self.path = Path(directory.name) / "content" / "library.sqlite3"
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.calls = 0
        self.threads = []
        self.selector = InstallationRepository(self.path)
        await self.run_worker(self.selector.validate_startup)
        self.store = await self.run_worker(lambda: self.selector.repository)
        self.host = LibraryHost(self.selector, self.run_worker)
        self.service = self.host.service
        self.addAsyncCleanup(self.service.async_close)
        self.blank = LogicalMessage.blank()

    async def start(self):
        await self.service.async_start()
        if self.host.connected_library is None:
            await self.host.async_attach_existing_connected(lambda: None)

    async def request(self, op, **fields):
        return await current.request(self.host, op, **fields)

    async def reconcile(self, prepared):
        return await self.request("reconcile", token=prepared["token"])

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

    def blocking_commit(self, *, before=False, failure=False):
        started, release = threading.Event(), threading.Event()

        def block(*_args):
            started.set()
            if not release.wait(2):
                raise RuntimeError("test release timeout")
            if failure:
                raise RuntimeError("Private content must not escape")

        method = "_before_commit" if before else "_after_commit"
        return started, release, patch.object(self.store, method, side_effect=block)

    async def prepare_create(self):
        return await current.prepare_board(self.host)

    async def test_semantic_parse_and_receipt_run_on_the_retained_worker(self):
        from custom_components.vestahome import connected_library_wire

        await self.start()
        main_thread = threading.get_ident()
        observed = []
        original = connected_library_wire.parse

        def parse_on_worker(payload):
            observed.append(threading.get_ident())
            self.assertNotEqual(threading.get_ident(), main_thread)
            return original(payload)

        with patch.object(connected_library_wire, "parse", side_effect=parse_on_worker):
            token = await self.prepare_create()
            result = await self.execute_create(token)
            self.assertEqual(await self.reconcile(token), result)
            self.assertEqual(len(observed), 4)
        with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
            await self.host.connected_library.request(
                current.ACTOR, '{"version":2,"op":"items","op":"categories"}', lambda: None
            )
        self.assertEqual(self.service.state, "ready")

    async def execute_create(self, token):
        return await self.request("execute", **token)

    async def test_start_gates_operations_and_all_io_runs_on_worker(self):
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            await self.service.async_storage_diagnostics()
        await self.start()
        token = await self.prepare_create()
        result = await self.execute_create(token)
        self.assertEqual(await self.reconcile(token), result)
        item = await self.request("get", identity=result["references"][0][0])
        self.assertEqual(item["message"], self.blank.to_data())
        self.assertEqual(len((await self.request("items", users_only=True))["entries"]), 1)
        self.assertIn(
            "Saved", [row["name"] for row in (await self.request("categories"))["entries"]]
        )
        self.assertTrue(all(identity != threading.get_ident() for identity in self.threads))
        await self.service.async_close()
        await self.service.async_close()
        with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
            await self.start()

    async def test_complete_five_thousand_identity_envelope_passes_async_admission(self):
        await self.start()
        identities = [str(UUID(int=index + 1)) for index in range(ORDER_IDS)]
        before = self.calls
        with self.assertRaisesRegex(LibraryError, "item_missing"):
            await current.prepare(
                self.host,
                "reorder_items",
                dict(category_id=SAVED_CATEGORY_ID, identities=identities, generation="0"),
            )
        self.assertGreater(self.calls, before)
        self.assertEqual((await self.request("items"))["generation"], "0")

    async def test_cancelled_caller_keeps_gate_and_committed_receipt(self):
        await self.start()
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
                attempts = [asyncio.create_task(self.request("items")) for _ in range(50)]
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
        result = await self.reconcile(token)
        self.assertEqual(result["generation"], "1")
        self.assertEqual(await self.execute_create(token), result)

    async def test_shutdown_timeout_keeps_admission_closed_until_worker_finishes(self):
        await self.start()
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
                result = await task
                await self.service.async_close()
        self.assertEqual(self.service.state, "closed")
        self.assertEqual(result["generation"], "1")

    async def test_cancelled_shutdown_waiter_does_not_cancel_worker(self):
        await self.start()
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
        await self.start()
        earlier = await current.prepare_board(self.host, "Earlier board")
        committed = await self.execute_create(earlier)
        token = await self.prepare_create()
        connected = self.host.connected_library
        started, release, block = self.blocking_commit(before=True, failure=True)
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
                await self.reconcile(token)
            await self.start()
            self.assertIs(self.host.connected_library, connected)
            self.assertIs(await self.run_worker(lambda: self.selector.repository), self.store)
            self.assertEqual(await self.reconcile(earlier), committed)
            self.assertIsNone(await self.reconcile(token))
            self.assertEqual((await self.execute_create(token))["generation"], "2")
        finally:
            loop.set_exception_handler(previous)

    async def test_start_failure_preserves_file_and_can_retry_after_external_repair(self):
        with patch.object(
            self.store, "validate_startup", side_effect=LibraryStorageError("invalid_library_store")
        ):
            before = self.path.read_bytes()
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                await self.start()
            self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.service.state, "failed")
        await self.start()
        self.assertEqual(self.service.state, "ready")

    async def test_retry_refuses_a_different_valid_collection_on_the_same_path(self):
        await self.start()
        owner = self.host.connected_library
        initial = await self.request("policy")
        with patch.object(
            owner.repository, "query", side_effect=LibraryStorageError("invalid_library_store")
        ):
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                await self.request("items")
        self.assertEqual(self.service.state, "failed")

        def change_collection(identity):
            with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                connection.execute("UPDATE collection SET collection_id=?", (identity,))
            return self.path.read_bytes()

        from uuid import uuid4

        replacement = await self.run_worker(lambda: change_collection(str(uuid4())))
        await self.host.async_start()
        self.assertEqual(self.host.error, "invalid_library_store")
        self.assertEqual(self.path.read_bytes(), replacement)
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            await self.request("items")
        await self.run_worker(lambda: change_collection(initial["collection"]))
        await self.host.async_start()
        self.assertIsNone(self.host.error)
        self.assertIs(self.host.connected_library, owner)
        self.assertEqual(await self.request("policy"), initial)

    async def test_cancelled_start_still_records_collection_on_retained_completion(self):
        started, release = threading.Event(), threading.Event()
        original = self.selector.validate_startup

        def validate():
            started.set()
            if not release.wait(5):
                raise RuntimeError("test release timeout")
            return original()

        with patch.object(self.selector, "validate_startup", side_effect=validate):
            task = asyncio.create_task(self.service.async_start())
            try:
                await self.wait_thread(started)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertEqual(self.service.state, "starting")
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await self.start()
            finally:
                release.set()
                await self.idle()
        await self.start()
        policy = await self.request("policy")
        self.assertEqual(self.service._startup_collection, policy["collection"])

    async def test_close_without_start_and_invalid_timeout(self):
        for timeout in (True, 0, -1, 2**10000, float("nan"), float("inf"), "5"):
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_timeout"):
                await self.service.async_close(timeout=timeout)
        await self.service.async_close()
        self.assertEqual(self.service.state, "closed")

    async def test_domain_rejections_do_not_disable_admission(self):
        await self.start()
        with self.assertRaisesRegex(LibraryError, "invalid_library_name"):
            invalid = await current.prepare(self.host, "add_category", {"name": "  "})
            await self.request("execute", **invalid)
        self.assertEqual(self.service.state, "ready")
        token = await self.prepare_create()
        await self.execute_create(token)
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            duplicate = await self.prepare_create()
            await self.execute_create(duplicate)
        self.assertEqual(self.service.state, "ready")

    async def test_mutable_order_is_snapshotted_before_executor_admission(self):
        await self.start()
        token = await current.prepare(self.host, "add_category", {"name": "Birthday"})
        await self.request("execute", **token)
        order = [row["id"] for row in (await self.request("categories"))["entries"]]
        prepared = await current.prepare(
            self.host, "reorder_categories", dict(identities=order, generation="1")
        )
        original = self.run_worker
        entered, release = asyncio.Event(), asyncio.Event()

        async def delayed(call):
            entered.set()
            await release.wait()
            return await original(call)

        self.service._executor = delayed
        task = asyncio.create_task(self.request("execute", **prepared))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            order.clear()
        finally:
            release.set()
        self.assertEqual((await task)["generation"], "1")

    async def test_wrong_loop_and_oversized_arguments_fail_before_worker_submission(self):
        await self.start()
        count = self.calls
        with patch("asyncio.get_running_loop", return_value=object()):
            with self.assertRaisesRegex(LibraryStorageError, "library_wrong_loop"):
                await self.service.async_storage_diagnostics()
        with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
            await self.host.connected_library.request(
                current.ACTOR, "x" * (REQUEST_BYTES + 1), lambda: None
            )
        self.assertEqual(self.calls, count)

    async def test_caller_detaches_after_actual_commit_and_reconciles_original_receipt(self):
        await self.start()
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
        result = await self.reconcile(token)
        self.assertEqual(result["generation"], "1")
        self.assertEqual(await self.execute_create(token), result)
