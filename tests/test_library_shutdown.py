"""Shutdown admission/deadline tests with inert owners and no HA or filesystem."""

import asyncio
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import LibraryHost, _retained_executor_job
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class LibraryShutdownTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_owned_scheduler_exits_without_ha_background_cancellation(self):
        owner = self.owner()
        scheduler = owner.scheduler = ScheduleRuntime(owner.service, lambda _: None, lambda: "UTC")
        entered = asyncio.Event()

        async def tick():
            entered.set()

        scheduler.tick = tick
        scheduler.start()
        await entered.wait()
        with patch("custom_components.vestahome.library_host._LOGGER.error") as logged:
            await owner.async_stop(None)
        self.assertTrue(scheduler.task.done())
        self.assertFalse(scheduler.task.cancelled())
        self.assertEqual(owner.service.state, "closed")
        logged.assert_not_called()

    async def test_retained_executor_drains_actual_work_after_ha_background_cancellation(self):
        owner = self.owner()
        loop = asyncio.get_running_loop()
        entered, release = Event(), Event()
        background = {loop.create_future()}
        executor = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(executor.shutdown)

        def submit(default, call):
            self.assertIsNone(default)
            return loop.run_in_executor(executor, call)

        hass = SimpleNamespace(loop=SimpleNamespace(run_in_executor=submit))
        owner.service._executor = lambda call: _retained_executor_job(hass, call)

        def work():
            entered.set()
            release.wait(5)
            return "settled"

        caller = asyncio.create_task(owner.service._call(work))

        async def poll():
            while True:
                await asyncio.sleep(0.001)

        heartbeat = asyncio.create_task(poll())
        try:
            async with asyncio.timeout(2):
                while not entered.is_set():
                    await asyncio.sleep(0)
            for future in background:
                future.cancel()
            with patch("custom_components.vestahome.library_host._LOGGER.error") as logged:
                stop = asyncio.create_task(owner.async_stop(None))
                await asyncio.sleep(0)
                self.assertFalse(stop.done())
                self.assertEqual(owner.service.state, "closing")
                release.set()
                self.assertEqual(await caller, "settled")
                await stop
                logged.assert_not_called()
        finally:
            release.set()
            await caller
            heartbeat.cancel()
            await asyncio.gather(heartbeat, return_exceptions=True)
        self.assertEqual(owner.service.state, "closed")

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

    async def test_early_failure_attempts_every_owner_once(self):
        owner = self.owner()
        calls = []

        async def failed():
            calls.append("board")
            raise RuntimeError("synthetic")

        async def append(name):
            calls.append(name)

        owner.board_configuration = SimpleNamespace(begin_close=lambda: None, stop=failed)
        owner.connected_library = SimpleNamespace(
            publications=SimpleNamespace(close=lambda: append("publication"))
        )
        owner.scheduler = SimpleNamespace(
            begin_close=lambda: (), wait_closed=lambda tasks: append("schedule")
        )
        owner.adoption = SimpleNamespace(disable=lambda: None, drain=lambda: append("adoption"))
        with patch("custom_components.vestahome.library_host._LOGGER.error") as logged:
            await owner.async_stop(None)
            await owner.async_stop(None)
        self.assertEqual(calls, ["board", "publication", "schedule", "adoption"])
        self.assertEqual(owner.service.state, "closed")
        logged.assert_called_once()

    async def test_throwing_wait_cannot_skip_actual_scheduler_task(self):
        owner = self.owner()
        entered, release = asyncio.Event(), asyncio.Event()

        async def active():
            entered.set()
            await release.wait()

        async def failed(tasks):
            raise RuntimeError("synthetic")

        task = asyncio.create_task(active())
        owner.scheduler = SimpleNamespace(begin_close=lambda: (task,), wait_closed=failed)
        with patch("custom_components.vestahome.library_host._LOGGER.error"):
            stop = asyncio.create_task(owner.async_stop(None))
            try:
                await entered.wait()
                await asyncio.sleep(0)
                self.assertEqual(owner.service.state, "closing")
                self.assertFalse(stop.done())
            finally:
                release.set()
                await stop
        self.assertEqual(owner.service.state, "closed")

    async def test_late_ack_writer_has_exact_permission_and_finishes_before_sql(self):
        owner = self.owner()
        entered, release = asyncio.Event(), asyncio.Event()
        calls = []

        async def publisher():
            owner.service.begin_publication_history()
            entered.set()
            try:
                await release.wait()
                task = asyncio.create_task(owner.service._call(lambda: calls.append("capture")))
                owner.service.retain_history_capture(task)
                await task
            finally:
                owner.service.end_publication_history()

        publisher_task = asyncio.create_task(publisher())
        await entered.wait()
        stop = asyncio.create_task(owner.async_stop(None))
        try:
            await asyncio.sleep(0)
            self.assertEqual(owner.service.state, "closing")
            self.assertFalse(stop.done())
            with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
                await owner.service._call(lambda: calls.append("external"))
        finally:
            release.set()
            await publisher_task
            await stop
        self.assertEqual(calls, ["capture"])
        self.assertEqual(owner.service.state, "closed")

    async def test_begin_callback_failure_still_fences_and_drains(self):
        owner = self.owner()
        calls = []

        def fail():
            raise RuntimeError("synthetic")

        async def stop():
            calls.append("stop")

        owner.board_configuration = SimpleNamespace(begin_close=fail, stop=stop)
        with patch("custom_components.vestahome.library_host._LOGGER.error"):
            await owner.async_stop(None)
        self.assertEqual(calls, ["stop"])
        self.assertEqual(owner.service.state, "closed")
        self.assertEqual(owner.error, "library_shutdown_incomplete")

    async def test_unrelated_task_cannot_register_a_late_capture(self):
        owner = self.owner()
        owner.service.begin_shutdown()
        task = asyncio.create_task(asyncio.sleep(0))
        with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
            owner.service.retain_history_capture(task)
        with self.assertRaises(asyncio.CancelledError):
            await task
        await owner.service.async_close()

    async def test_settings_pending_is_retained_when_stop_raises_before_waiting(self):
        owner = self.owner()
        entered, release = asyncio.Event(), asyncio.Event()

        async def pending():
            entered.set()
            await release.wait()

        async def failed():
            raise RuntimeError("synthetic")

        task = asyncio.create_task(pending())
        owner.shared_settings = SimpleNamespace(
            host=SimpleNamespace(_pending=task, begin_close=lambda: None, stop=failed)
        )
        with patch("custom_components.vestahome.library_host._LOGGER.error"):
            stop = asyncio.create_task(owner.async_stop(None))
            try:
                await entered.wait()
                await asyncio.sleep(0)
                self.assertFalse(stop.done())
                self.assertEqual(owner.service.state, "closing")
            finally:
                release.set()
                await stop
        self.assertEqual(owner.service.state, "closed")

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
