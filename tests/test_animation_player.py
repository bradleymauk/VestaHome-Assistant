"""Deterministic player lifecycle tests: no real clock, HA or network."""

import asyncio
import selectors
import time
import unittest

from custom_components.vestahome.animation_player import AnimationPlayer
from custom_components.vestahome.domain.animation import AnimationError
from tests.test_animation import message


class NoIoSelector(selectors.SelectSelector):
    """Windows select rejects empty descriptor sets; these tests have no I/O."""

    def register(self, *args, **kwargs):
        raise RuntimeError("I/O registration is forbidden in coroutine-only tests.")

    def select(self, timeout=None):
        if timeout is None or timeout > 2:
            raise RuntimeError("Coroutine-only tests require bounded timer waits.")
        if timeout:
            time.sleep(timeout)
        return []


class SocketFreeTestLoop(asyncio.SelectorEventLoop):
    """Single-thread coroutine tests need no wake-up pipe or external I/O.

    Keep the foundation socket audit fully enforced, including on Windows where
    the standard loop creates an INET socket pair. This pinned-runtime test loop
    omits only its private wake-up pipe; cross-thread wake-ups fail explicitly.
    Production code still runs on the host's ordinary event loop.
    """

    def __init__(self):
        super().__init__(selector=NoIoSelector())

    def _make_self_pipe(self):
        pass

    def _close_self_pipe(self):
        pass

    def _write_to_self(self):
        raise RuntimeError("Cross-thread scheduling is not supported by this test loop.")


class PlayerTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_completion_and_idempotent_close(self):
        delays = []

        async def wait(delay):
            delays.append(delay)
            await asyncio.sleep(0)

        player = AnimationPlayer(message(), wait=wait)
        await player.async_play(message([(0, 0, "C")]), flap_ticks=10)
        self.assertEqual(delays, [0.000001, 0.000001])
        self.assertEqual(player.rendered, message([(0, 0, "C")]))
        await player.async_close()
        await player.async_close()
        with self.assertRaises(RuntimeError):
            await player.async_play(message())

    async def test_cancel_and_close_drain(self):
        started, released = asyncio.Event(), asyncio.Event()

        async def wait(_delay):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                released.set()

        player = AnimationPlayer(message(), wait=wait)
        task = asyncio.create_task(player.async_play(message([(0, 0, "B")])))
        try:
            await asyncio.wait_for(started.wait(), 2)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(released.is_set())
            self.assertEqual(player.rendered, message())
            started.clear()
            released.clear()
            task = asyncio.create_task(player.async_play(message([(0, 0, "C")])))
            await asyncio.wait_for(started.wait(), 2)
            await player.async_close()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(released.is_set())
            self.assertEqual(player.rendered, message())
        finally:
            await player.async_close()

    async def test_superseded_late_wait_cannot_overwrite_new_target(self):
        stalled, release = asyncio.Event(), asyncio.Event()
        observed, calls = [], 0

        async def wait(_delay):
            nonlocal calls
            calls += 1
            observed.append(player.rendered.bits[0][0])
            if calls == 2:
                stalled.set()
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    # Deliberately misbehaving old wait to prove generation fencing.
                    await release.wait()
            else:
                await asyncio.sleep(0)

        player = AnimationPlayer(message(), wait=wait)
        old = asyncio.create_task(player.async_play(message([(0, 0, "C")]), flap_ticks=1))
        try:
            await asyncio.wait_for(stalled.wait(), 2)
            self.assertEqual(player.rendered.bits[0][0], "B")
            await player.async_play(message([(0, 0, "D")]), flap_ticks=1)
            self.assertEqual(observed, ["A", "B", "B", "C"])
            self.assertEqual(player.rendered.bits[0][0], "D")
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await old
            self.assertEqual(player.rendered.bits[0][0], "D")
        finally:
            release.set()
            await player.async_close()
            await asyncio.gather(old, return_exceptions=True)

    async def test_invalid_replacement_keeps_existing_animation(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def wait(_delay):
            started.set()
            await release.wait()

        player = AnimationPlayer(message(), wait=wait)
        old = asyncio.create_task(player.async_play(message([(0, 0, "B")])))
        try:
            await asyncio.wait_for(started.wait(), 2)
            with self.assertRaises(AnimationError):
                await player.async_play(message(), strategy="invalid")
            self.assertFalse(old.done())
            release.set()
            await old
            self.assertEqual(player.rendered.bits[0][0], "B")
        finally:
            release.set()
            await player.async_close()
            await asyncio.gather(old, return_exceptions=True)
