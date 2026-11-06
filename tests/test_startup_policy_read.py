"""Real retained Library gate and policy owner over disposable SQL/fake executor."""

import asyncio
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.computer_host import Computers
from custom_components.vestahome.connected_library_host import ConnectedLibraryHost
from custom_components.vestahome.library_database import LibraryStorageError
from tests import test_library_service as service_fixture
from tests.test_animation_player import SocketFreeTestLoop


class StartupPolicyReadTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop
    asyncSetUp = service_fixture.LibraryServiceTests.asyncSetUp
    run_worker = service_fixture.LibraryServiceTests.run_worker
    wait_thread = service_fixture.LibraryServiceTests.wait_thread

    async def hold(self):
        entered, release = threading.Event(), threading.Event()

        def work():
            entered.set()
            if not release.wait(5):
                raise AssertionError("Owned startup barrier was not released.")

        task = asyncio.create_task(self.service._call(work))
        await self.wait_thread(entered)
        return task, release

    async def test_actual_computer_policy_startup_waits_for_retained_worker(self):
        await self.service.async_start()
        owner = Computers(
            SimpleNamespace(
                config=SimpleNamespace(path=lambda *parts: str(self.path.parent.joinpath(*parts)))
            ),
            SimpleNamespace(service=self.service),
        )
        task, release = await self.hold()
        read = asyncio.create_task(owner.load(startup=True))
        try:
            await asyncio.sleep(0)
            self.assertIsNone(owner.snapshot)
            self.assertFalse(read.done())
            normal = asyncio.create_task(self.service._call(lambda: None))
            await asyncio.sleep(0)
            self.assertFalse(normal.done())
            normal.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await normal
        finally:
            release.set()
            await task
            await read
        self.assertIsNotNone(owner.snapshot)

    async def test_connected_startup_read_preserves_existing_serialization(self):
        await self.service.async_start()
        host = ConnectedLibraryHost(SimpleNamespace(service=self.service), None, None)
        task, release = await self.hold()
        calls = []
        read = asyncio.create_task(host.async_startup_read(lambda: calls.append("read")))
        try:
            await asyncio.sleep(0)
            self.assertEqual(calls, [])
        finally:
            release.set()
            await task
            await read
        self.assertEqual(calls, ["read"])

    async def test_normal_connected_request_waits_for_other_retained_library_work(self):
        await self.service.async_start()
        host = ConnectedLibraryHost(SimpleNamespace(service=self.service), None, None)
        task, release = await self.hold()
        calls = []
        read = asyncio.create_task(host._call(lambda: calls.append("normal")))
        try:
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            self.assertFalse(read.done(), "A normal tab read must wait, not reject busy work.")
            self.assertEqual(calls, [])
        finally:
            release.set()
            await task
            await asyncio.gather(read, return_exceptions=True)
        self.assertIsNone(read.exception())
        self.assertEqual(calls, ["normal"])

    async def test_cancelled_wait_does_not_cancel_worker_or_dispatch_policy_read(self):
        await self.service.async_start()
        task, release = await self.hold()
        calls = []
        read = asyncio.create_task(self.service.async_startup_read(lambda: calls.append("read")))
        try:
            await asyncio.sleep(0)
            read.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await read
            self.assertFalse(task.done())
            self.assertEqual(calls, [])
        finally:
            release.set()
            await task

    async def test_normal_connected_wait_expires_without_dispatch_or_worker_cancellation(self):
        await self.service.async_start()
        host = ConnectedLibraryHost(SimpleNamespace(service=self.service), None, None)
        task, release = await self.hold()
        calls = []
        try:
            with patch("custom_components.vestahome.library_work.WAIT_SECONDS", 0.01):
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await host._call(lambda: calls.append("late"))
            self.assertEqual(calls, [])
            self.assertFalse(task.done())
        finally:
            release.set()
            await task
        self.assertEqual(calls, [])

    async def test_admitted_read_failure_is_never_replayed(self):
        await self.service.async_start()
        calls = []

        def failure():
            calls.append("read")
            raise LibraryStorageError("library_busy")

        with self.assertRaises(LibraryStorageError):
            await self.service.async_startup_read(failure)
        self.assertEqual(calls, ["read"])

    async def test_backup_and_closed_state_cannot_admit_startup_policy(self):
        await self.service.async_start()
        self.service.backup_paused = True
        calls = []
        with self.assertRaises(LibraryStorageError):
            await self.service.async_startup_read(lambda: calls.append("read"))
        self.service.backup_paused = False
        await self.service.async_close()
        with self.assertRaises(LibraryStorageError):
            await self.service.async_startup_read(lambda: calls.append("read"))
        self.assertEqual(calls, [])

    async def test_completed_batch_allows_next_read_without_idle_polling(self):
        await self.service.async_start()
        for _ in range(20):
            self.assertEqual(await self.service._read(lambda: "policy"), "policy")
