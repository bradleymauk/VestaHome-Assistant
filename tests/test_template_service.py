"""One retained worker for starter metadata, without sockets, HA or real data."""

import asyncio
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_service import LibraryService
from custom_components.vestahome.template_store import TemplateStore
from tests.test_animation_player import SocketFreeTestLoop


class TemplateServiceTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        directory = TemporaryDirectory(prefix="vestahome-template-worker-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.library = SqliteLibrary(self.root / "library.sqlite3")
        await self.worker(self.library.database.create)
        self.templates = TemplateStore(self.root / "templates.sqlite3")
        self.service = LibraryService(self.library, self.worker, templates=self.templates)
        self.addAsyncCleanup(self.service.async_close)
        await self.service.async_start()

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def request(self, **request):
        return json.loads(await self.service.async_templates_request(json.dumps(request)))

    async def mixed_request(self):
        state = await self.request(op="initialize")
        await self.request(
            op="hide",
            request_id=str(uuid4()),
            store_id=state["store_id"],
            generation="0",
            identities=["warm-welcome"],
        )
        item = await self.worker(
            lambda: self.library.create(
                "Synthetic mixed", SAVED_CATEGORY_ID, LogicalMessage.blank()
            )
        )
        await self.worker(lambda: self.library.delete(item.id, item.revision))
        generation = await self.worker(lambda: self.library.generation)
        return dict(
            command="restore",
            board_ids=[item.id],
            generation=str(generation),
            store_id=state["store_id"],
            template_generation="1",
            template_ids=["warm-welcome"],
            confirm=False,
        )

    async def test_mixed_caller_cancellation_retains_single_worker_until_shared_commit(self):
        arguments = await self.mixed_request()
        token = await self.request(op="mixed_prepare", arguments=arguments)
        started, release = threading.Event(), threading.Event()

        def hold(_connection):
            started.set()
            if not release.wait(3):
                raise RuntimeError("Synthetic release timeout")

        with patch.object(self.library, "_before_commit", side_effect=hold):
            task = asyncio.create_task(
                self.request(op="mixed_execute", arguments=arguments, token=token)
            )
            try:
                async with asyncio.timeout(2):
                    while not started.is_set():
                        await asyncio.sleep(0.001)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                for operation in (
                    self.service.async_get_playground,
                    lambda: self.request(op="status"),
                ):
                    with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                        await operation()
            finally:
                release.set()
            async with asyncio.timeout(2):
                while self.service._worker is not None:
                    await asyncio.sleep(0.001)
        result = await self.request(op="mixed_reconcile", arguments=arguments, token=token)
        self.assertEqual((result["status"], result["affected"]), ("committed", "2"))
        self.assertEqual(
            await self.request(op="mixed_execute", arguments=arguments, token=token), result
        )
        self.assertEqual(self.service.state, "ready")

    async def test_mixed_shutdown_closes_admission_but_drains_the_original_commit(self):
        arguments = await self.mixed_request()
        token = await self.request(op="mixed_prepare", arguments=arguments)
        started, release = threading.Event(), threading.Event()

        def hold(_connection):
            started.set()
            if not release.wait(3):
                raise RuntimeError("Synthetic release timeout")

        with patch.object(self.library, "_before_commit", side_effect=hold):
            operation = asyncio.create_task(
                self.request(op="mixed_execute", arguments=arguments, token=token)
            )
            closing = None
            try:
                async with asyncio.timeout(2):
                    while not started.is_set():
                        await asyncio.sleep(0.001)
                closing = asyncio.create_task(self.service.async_close(timeout=2))
                await asyncio.sleep(0)
                self.assertEqual(self.service.state, "closing")
                self.assertFalse(closing.done())
                with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
                    await self.request(op="status")
            finally:
                release.set()
                result = await operation
                if closing is not None:
                    await closing
        self.assertEqual(result["affected"], "2")
        self.assertEqual(self.service.state, "closed")

    async def test_no_startup_creation_and_sidecar_failure_does_not_disable_library(self):
        self.assertFalse(self.templates.path.exists())
        before = (self.root / "library.sqlite3").read_bytes()
        self.assertEqual((await self.request(op="status"))["state"], "uninitialized")
        await self.request(op="initialize")
        self.assertEqual((self.root / "library.sqlite3").read_bytes(), before)
        self.templates.path.write_bytes(b"Synthetic corrupt metadata")
        with self.assertRaisesRegex(LibraryError, "templates_unavailable"):
            await self.request(op="status")
        self.assertEqual(self.service.state, "ready")
        self.assertIsNotNone(await self.service.async_get_playground())

    async def test_cancelled_caller_keeps_worker_owned_and_original_receipt_reconcilable(self):
        state = await self.request(op="initialize")
        request = dict(
            op="hide",
            request_id=str(uuid4()),
            store_id=state["store_id"],
            generation="0",
            identities=["warm-welcome"],
        )
        started, release = threading.Event(), threading.Event()

        def hold(_connection):
            started.set()
            if not release.wait(3):
                raise RuntimeError("Synthetic release timeout")

        with patch.object(self.templates, "_before_commit", side_effect=hold):
            operation = asyncio.create_task(self.request(**request))
            try:
                async with asyncio.timeout(2):
                    while not started.is_set():
                        await asyncio.sleep(0.001)
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await self.service.async_get_playground()
                operation.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await operation
            finally:
                release.set()
            async with asyncio.timeout(2):
                while self.service._worker is not None:
                    await asyncio.sleep(0.001)
        self.assertEqual((await self.request(**request))["generation"], "1")
        self.assertEqual((await self.request(op="status"))["generation"], "1")
