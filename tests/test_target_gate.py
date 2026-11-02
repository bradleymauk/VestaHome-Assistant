"""Synthetic target churn, waiter cancellation and independent-target admission."""

import asyncio
import unittest
from uuid import UUID

from custom_components.vestahome.rotation_runtime import RotationRuntime
from custom_components.vestahome.target_gate import TargetGate
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class TargetGateTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_waiter_keeps_the_same_entry_until_it_releases(self):
        entries = {}
        first, second = TargetGate(entries, 1), TargetGate(entries, 1)
        await first.acquire()
        waiting = asyncio.create_task(second.acquire())
        await asyncio.sleep(0)
        self.assertFalse(waiting.done())
        self.assertEqual(len(entries), 1)
        first.release()
        await waiting
        self.assertTrue(second.locked())
        self.assertEqual(len(entries), 1)
        second.release()
        self.assertEqual(entries, {})

    async def test_cancelled_waiter_does_not_remove_the_holders_gate(self):
        entries = {}
        first, waiting = TargetGate(entries, 1), TargetGate(entries, 1)
        await first.acquire()
        task = asyncio.create_task(waiting.acquire())
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(first.locked())
        async with TargetGate(entries, 2):
            self.assertEqual(len(entries), 2)
        first.release()
        self.assertEqual(entries, {})

    async def test_failed_body_releases_the_entry(self):
        entries = {}
        with self.assertRaises(OSError):
            async with TargetGate(entries, 1):
                raise OSError("synthetic")
        self.assertEqual(entries, {})

    async def test_real_owner_churn_and_failed_store_shutdown_release_caches(self):
        class Store:
            def __init__(self):
                self.fail = False

            def active(self, _target):
                return None

            def interrupt(self):
                if self.fail:
                    raise OSError("synthetic")
                return 0

        async def call(method, *args):
            return method(*args)

        async def send(*args):
            return True

        store = Store()
        runtime = RotationRuntime(store, call, send, send)
        for index in range(1, 1025):
            await runtime.publish_single(UUID(int=index), UUID(int=1), send)
            if index % 64 == 0:
                await asyncio.sleep(0)
        self.assertEqual(runtime.targets, {})
        runtime.clocks[UUID(int=1)] = (UUID(int=2), 0)
        store.fail = True
        with self.assertRaises(OSError):
            await runtime.close()
        self.assertEqual(runtime.clocks, {})
        self.assertEqual(runtime.targets, {})
