"""Offline native-lifetime ordering with inert HA-base and History boundaries."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.coordinator_shutdown import (
    CoordinatorShutdown,
    CoordinatorShutdownError,
)
from custom_components.vestahome.errors import InvalidAuth
from tests.test_animation_player import SocketFreeTestLoop


class CoordinatorShutdownTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def owner(self):
        return SimpleNamespace(
            _closing=False,
            _generation=1,
            _verification_tasks=set(),
            _read_task=None,
            _read_lock=asyncio.Lock(),
            _send_task=None,
            _verification_task=None,
            _history=None,
            _close_presentations=lambda: None,
            _invalidate_readback=lambda: None,
        )

    async def test_observed_provider_failure_is_not_an_incomplete_cleanup(self):
        owner = self.owner()
        entered = asyncio.Event()

        async def provider():
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                raise InvalidAuth() from None

        async def base():
            return None

        owner._send_task = asyncio.create_task(provider())
        await entered.wait()
        await CoordinatorShutdown(owner, base).close()
        self.assertTrue(owner._closing)
        self.assertIsInstance(owner._send_task.exception(), InvalidAuth)

    async def test_base_failure_still_cancels_io_and_closes_history_once(self):
        owner = self.owner()
        calls = []

        async def base():
            calls.append("base")
            raise RuntimeError("synthetic private input must not escape")

        async def history():
            calls.append("history")

        task = asyncio.create_task(asyncio.sleep(60))
        owner._read_task = task
        owner._history = SimpleNamespace(async_close=history)
        stop = CoordinatorShutdown(owner, base)
        for _ in range(2):
            with self.assertRaisesRegex(
                CoordinatorShutdownError, "^Board shutdown is incomplete.$"
            ):
                await stop.close()
        self.assertTrue(task.cancelled())
        self.assertTrue(owner._closing)
        self.assertEqual(owner._generation, 2)
        self.assertCountEqual(calls, ["base", "history"])

    async def test_cancelled_caller_does_not_cancel_retained_stop_or_reissue_cancellation(self):
        owner = self.owner()
        entered, release, history = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def work():
            entered.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                await release.wait()  # Model an admitted provider ignoring cancellation.

        async def base():
            return None

        async def close_history():
            history.set()

        task = owner._send_task = asyncio.create_task(work())
        await entered.wait()
        owner._history = SimpleNamespace(async_close=close_history)
        stop = CoordinatorShutdown(owner, base)
        caller = asyncio.create_task(stop.close())
        await asyncio.sleep(0)
        caller.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await caller
        try:
            self.assertFalse(stop.task.cancelled())
            self.assertFalse(history.is_set())
            self.assertEqual(task.cancelling(), 1)
        finally:
            release.set()
            await stop.close()
        self.assertTrue(history.is_set())
        self.assertEqual(task.cancelling(), 1)

    async def test_base_hang_does_not_prevent_io_cleanup_and_deadline_retains_completion(self):
        owner = self.owner()
        release, history = asyncio.Event(), asyncio.Event()

        async def base():
            await release.wait()

        async def close_history():
            history.set()

        owner._history = SimpleNamespace(async_close=close_history)
        stop = CoordinatorShutdown(owner, base)
        budget = asyncio.timeout(None)
        try:
            # Expire the caller's deadline once cleanup is observed while HA's
            # polling shutdown remains held. Wall-clock scheduling is irrelevant.
            with patch(
                "custom_components.vestahome.coordinator_shutdown.asyncio", wraps=asyncio
            ) as port:
                port.timeout.return_value = budget
                caller = asyncio.create_task(stop.close())
                async with asyncio.timeout(5):
                    await history.wait()
                budget.reschedule(asyncio.get_running_loop().time())
                with self.assertRaises(CoordinatorShutdownError):
                    await caller
            first = stop.task
            self.assertFalse(first.done())
        finally:
            release.set()
            await stop.close()
        self.assertIs(first, stop.task)

    async def test_presentation_failure_cannot_skip_io_or_history(self):
        owner = self.owner()
        history = asyncio.Event()

        def failed():
            raise RuntimeError("synthetic")

        async def base():
            return None

        async def close_history():
            history.set()

        owner._close_presentations = failed
        owner._history = SimpleNamespace(async_close=close_history)
        with self.assertRaises(CoordinatorShutdownError):
            await CoordinatorShutdown(owner, base).close()
        self.assertTrue(history.is_set())

    async def test_sync_base_callback_failure_cannot_skip_history(self):
        owner = self.owner()
        history = asyncio.Event()

        def failed():
            raise RuntimeError("synthetic")

        async def close_history():
            history.set()

        owner._history = SimpleNamespace(async_close=close_history)
        with self.assertRaises(CoordinatorShutdownError):
            await CoordinatorShutdown(owner, failed).close()
        self.assertTrue(history.is_set())

    async def test_history_failure_is_observed_after_other_children_settle(self):
        owner = self.owner()
        settled = asyncio.Event()

        async def base():
            settled.set()

        async def failed():
            raise RuntimeError("synthetic")

        owner._history = SimpleNamespace(async_close=failed)
        stop = CoordinatorShutdown(owner, base)
        with self.assertRaises(CoordinatorShutdownError):
            await stop.close()
        self.assertTrue(settled.is_set())
        self.assertIsNotNone(stop.task.exception())

    async def test_base_cancellation_does_not_cancel_history_or_reinterpret_ack(self):
        owner = self.owner()
        settled = asyncio.Event()
        owner._publish_status = "acknowledged"

        async def base():
            raise asyncio.CancelledError

        async def history():
            settled.set()

        owner._history = SimpleNamespace(async_close=history)
        stop = CoordinatorShutdown(owner, base)
        with self.assertRaises(CoordinatorShutdownError):
            await stop.close()
        self.assertTrue(settled.is_set())
        self.assertEqual(owner._publish_status, "acknowledged")

    async def test_completed_provider_still_waits_for_enclosing_observation_section(self):
        owner = self.owner()
        entered, release, history_closed = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def observation():
            async with owner._read_lock:
                entered.set()
                await release.wait()

        async def base():
            return None

        async def history():
            history_closed.set()

        owner._history = SimpleNamespace(async_close=history)
        work = asyncio.create_task(observation())
        await entered.wait()
        stop = CoordinatorShutdown(owner, base)
        closing = asyncio.create_task(stop.close())
        try:
            await asyncio.sleep(0)
            self.assertFalse(history_closed.is_set())
            self.assertFalse(closing.done())
        finally:
            release.set()
            await work
            await closing
        self.assertTrue(history_closed.is_set())
