"""Shutdown admission/deadline tests with inert owners and no HA or filesystem."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import LibraryHost
from tests.test_animation_player import SocketFreeTestLoop


class LibraryShutdownTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def owner(self):
        async def executor(call):
            return call()

        repository = SimpleNamespace(page_items=lambda **_kwargs: self.fail("Closed work executed"))
        owner = LibraryHost(repository, executor)
        owner.service._state = "ready"
        return owner

    async def test_scheduler_failure_still_closes_library_and_retains_owner(self):
        owner = self.owner()

        async def failed(_tasks):
            raise TimeoutError

        owner.scheduler = SimpleNamespace(begin_close=lambda: (), wait_closed=failed)
        with patch("custom_components.vestahome.library_host._LOGGER.error") as logged:
            await owner.async_stop(None)
        logged.assert_called_once_with(
            "Library shutdown is incomplete; pending ownership retained."
        )
        self.assertEqual(owner.service.state, "closed")
        self.assertEqual(owner.error, "library_shutdown_incomplete")
        with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
            await owner.service.async_start()

    async def test_cancelled_stop_retains_drain_and_immediately_rejects_new_work(self):
        owner = self.owner()
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(_tasks):
            entered.set()
            await release.wait()

        owner.scheduler = SimpleNamespace(begin_close=lambda: (), wait_closed=held)
        stop = asyncio.create_task(owner.async_stop(None))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            stop.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await stop
            self.assertEqual(owner.service.state, "closing")
            with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
                await owner.service.async_page_items()
            self.assertFalse(owner._stop_task.cancelled())
        finally:
            release.set()
            await owner._stop_task
        self.assertEqual(owner.service.state, "closed")

    async def test_timeout_reuses_one_retained_drain(self):
        owner = self.owner()
        release = asyncio.Event()

        async def held(_tasks):
            await release.wait()

        owner.scheduler = SimpleNamespace(begin_close=lambda: (), wait_closed=held)
        with (
            patch("custom_components.vestahome.library_host.SHUTDOWN_SECONDS", 0.01),
            patch("custom_components.vestahome.library_host._LOGGER.error"),
        ):
            try:
                await owner.async_stop(None)
                drain = owner._stop_task
                await owner.async_stop(None)
                self.assertIs(owner._stop_task, drain)
                self.assertEqual(owner.service.state, "closing")
            finally:
                release.set()
                await owner._stop_task
        self.assertEqual(owner.service.state, "closed")

    async def test_drain_permission_belongs_to_captured_task_not_child_or_external_tasks(self):
        owner = self.owner()
        release = asyncio.Event()
        calls = []

        async def admitted():
            await release.wait()
            self.assertIsNone(await owner.service._call(lambda: calls.append("receipt")))
            child = asyncio.create_task(owner.service._call(lambda: calls.append("child")))
            with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
                await child

        task = asyncio.create_task(admitted())
        owner.service.begin_shutdown((task,))
        try:
            with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
                await owner.service._call(lambda: calls.append("external"))
        finally:
            release.set()
            await task
            await owner.service.async_close()
        self.assertEqual(calls, ["receipt"])
        self.assertEqual(owner.service.state, "closed")
