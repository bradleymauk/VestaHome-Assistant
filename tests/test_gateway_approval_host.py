"""Retained approval I/O with synthetic identity and owned completion barriers."""

import asyncio
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.gateway_approval_host import ApprovalHost
from custom_components.vestahome.gateway_approval_store import ApprovalStore
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import SCOPES, GatewayAuthorizationError
from tests import test_gateway_authorization as authorization
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_approvals import COORDINATOR, ORIGIN, initial


class MemoryStore:
    def __init__(self):
        self.state = initial()
        self.writes = 0

    def load(self):
        return self.state

    def save(self, expected, proposed):
        if expected != self.state:
            raise ApprovalError()
        self.writes += 1
        self.state = proposed
        return proposed


class HostTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        await authorization.AuthorizationTests.asyncSetUp(self)
        self.principal = await authorization.AuthorizationTests.bind(self)
        self.store = MemoryStore()

        async def execute(call):
            return call()

        self.host = ApprovalHost(self.store, execute, self.owner)
        await self.host.read()

    async def asyncTearDown(self):
        await self.host.async_stop()
        await authorization.AuthorizationTests.asyncTearDown(self)

    async def save(self):
        return await self.host.approve(self.principal, "client-a", SCOPES, frozenset({"board-a"}))

    async def activate(self):
        state = await self.save()
        self.host.resume(self.principal, "client-a", state.rows[0].epoch)
        return self.host.admit(self.principal, "client-a", "content")

    async def test_load_and_durable_approval_are_not_active_permission(self):
        with self.assertRaises(GatewayAuthorizationError):
            self.host.admit(self.principal, "client-a", "content")
        state = await self.save()
        with self.assertRaises(GatewayAuthorizationError):
            self.host.admit(self.principal, "client-a", "content")
        self.host.resume(self.principal, "client-a", state.rows[0].epoch)
        self.host.admit(self.principal, "client-a", "content").check()

    async def test_restart_requires_explicit_resume_and_fresh_matching_identity(self):
        lease = await self.activate()
        await self.host.async_stop()
        self.host = ApprovalHost(self.store, self.host.execute, self.owner)
        await self.host.read()
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()
        with self.assertRaises(GatewayAuthorizationError):
            self.host.admit(self.principal, "client-a", "content")
        self.host.resume(self.principal, "client-a", 1)
        self.host.admit(self.principal, "client-a", "content").check()
        self.auth.revoke()
        with self.assertRaises(GatewayAuthorizationError):
            self.host.admit(self.principal, "client-a", "content")

    async def test_unpair_repair_rejects_old_epoch_and_old_lease(self):
        lease = await self.activate()
        await self.host.unpair("client-a", 1, lambda: None)
        state = await self.save()
        self.assertEqual(state.rows[0].epoch, 3)
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()
        with self.assertRaises(GatewayAuthorizationError):
            self.host.resume(self.principal, "client-a", 1)
        with self.assertRaises(ApprovalError):
            await self.host.unpair("client-a", 1, lambda: None)
        self.host.resume(self.principal, "client-a", 3)
        self.host.admit(self.principal, "client-a", "content").check()

    async def test_read_revalidation_retires_runtime_grants(self):
        lease = await self.activate()
        await self.host.read()
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()
        with self.assertRaises(GatewayAuthorizationError):
            self.host.admit(self.principal, "client-a", "content")

    async def test_cancelled_write_remains_owned_busy_and_cannot_activate_late(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(call):
            entered.set()
            await release.wait()
            return call()

        self.host.execute = held
        task = asyncio.create_task(self.save())
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            with self.assertRaises(ApprovalError):
                await self.host.read()
            with self.assertRaises(ApprovalError):
                self.host.resume(self.principal, "client-a", 1)
            release.set()
            await self.host._pending
            self.assertEqual(self.store.writes, 1)
            self.assertTrue(self.host.ready)
            with self.assertRaises(GatewayAuthorizationError):
                self.host.admit(self.principal, "client-a", "content")
        finally:
            release.set()

    async def test_shutdown_closes_immediately_and_repeated_cancellation_keeps_drain(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(call):
            entered.set()
            await release.wait()
            return call()

        self.host.execute = held
        task = asyncio.create_task(self.save())
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            stop = asyncio.create_task(self.host.async_stop())
            await asyncio.sleep(0)
            self.assertTrue(self.host.closed)
            self.assertFalse(stop.done())
            deadline = self.host._stop_deadline
            stop.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await stop
            repeated = asyncio.create_task(self.host.async_stop())
            release.set()
            with self.assertRaises(ApprovalError):
                await task
            await repeated
            self.assertEqual(self.host._stop_deadline, deadline)
            self.assertFalse(self.host.ready)
            self.assertEqual(self.store.writes, 1)
        finally:
            release.set()

    async def test_before_and_after_commit_failures_block_grants_until_revalidated(self):
        for after_commit in (False, True):
            original = self.store.save

            def fail(expected, proposed, *, original=original, after=after_commit):
                if after:
                    original(expected, proposed)
                raise OSError("synthetic-private-detail")

            self.store.save = fail
            with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
                await self.save()
            self.assertFalse(self.host.ready)
            with self.assertRaises(ApprovalError):
                await self.save()
            await self.host.read()
            self.assertEqual(bool(self.host.state.rows), after_commit)
            self.store.save = original
        self.assertEqual(self.store.writes, 1)

    async def test_dispatch_role_loss_or_closed_owner_cannot_write(self):
        self.user.is_admin = False
        with self.assertRaises(GatewayAuthorizationError):
            await self.save()
        self.assertEqual(self.store.writes, 0)

    async def test_load_failure_never_activates_cached_approval_or_allows_overwrite(self):
        lease = await self.activate()
        self.store.load = lambda: (_ for _ in ()).throw(OSError("synthetic-private-detail"))
        with self.assertRaises(ApprovalError):
            await self.host.read()
        with self.assertRaises(GatewayAuthorizationError):
            lease.check()
        with self.assertRaises(ApprovalError):
            await self.save()
        self.assertEqual(self.store.writes, 1)

    async def test_cancellation_during_admission_does_not_leave_abandoned_task(self):
        def denied():
            raise GatewayAuthorizationError()

        await self.save()
        with self.assertRaises(GatewayAuthorizationError):
            await self.host.unpair("client-a", 1, denied)
        self.assertEqual(self.store.writes, 1)
        self.assertFalse(self.host.busy)

    async def test_wrong_loop_and_wrong_epoch_are_rejected_without_io(self):
        await self.save()
        for epoch in (True, "1", 2):
            with self.assertRaises(GatewayAuthorizationError):
                self.host.resume(self.principal, "client-a", epoch)
        with patch(
            "custom_components.vestahome.gateway_approval_host.asyncio.get_running_loop",
            return_value=object(),
        ):
            with self.assertRaises(ApprovalError):
                await self.host.read()
        self.assertEqual(self.store.writes, 1)

    async def test_revocation_after_dispatch_can_store_intent_but_never_activates_it(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(call):
            entered.set()
            await release.wait()
            return call()

        self.host.execute = held
        task = asyncio.create_task(self.save())
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            self.auth.revoke()
            release.set()
            with self.assertRaises(GatewayAuthorizationError):
                await task
            self.assertEqual(self.store.writes, 1)
            with self.assertRaises(GatewayAuthorizationError):
                self.host.resume(self.principal, "client-a", 1)
        finally:
            release.set()

    async def test_queued_unpair_retires_old_lease_before_worker_dispatch(self):
        lease = await self.activate()
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(call):
            entered.set()
            await release.wait()
            return call()

        self.host.execute = held
        task = asyncio.create_task(self.host.unpair("client-a", 1, lambda: None))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            with self.assertRaises(GatewayAuthorizationError):
                lease.check()
            self.assertEqual(self.store.writes, 1)
            release.set()
            await task
            self.assertEqual(self.store.state.rows, ())
        finally:
            release.set()

    async def test_real_store_worker_restart_bridge_does_not_auto_activate(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-approval-bridge-") as temporary:
            with ThreadPoolExecutor(max_workers=1) as pool:

                async def execute(call):
                    future = pool.submit(call)
                    # Test-only polling avoids an asyncio socketpair/cross-thread
                    # callback. Production will use HA's executor, not this loop.
                    async with asyncio.timeout(5):
                        while not future.done():
                            await asyncio.sleep(0.001)
                    return future.result()

                path = Path(temporary) / "approvals"
                host = ApprovalHost(ApprovalStore(path, ORIGIN, COORDINATOR), execute, self.owner)
                try:
                    await host.read()
                    await host.approve(self.principal, "client-a", SCOPES, frozenset({"board-a"}))
                    host.resume(self.principal, "client-a", 1)
                    host.admit(self.principal, "client-a", "content").check()
                finally:
                    await host.async_stop()
                reopened = ApprovalHost(
                    ApprovalStore(path, ORIGIN, COORDINATOR), execute, self.owner
                )
                try:
                    state = await reopened.read()
                    self.assertEqual(state.rows[0].epoch, 1)
                    with self.assertRaises(GatewayAuthorizationError):
                        reopened.admit(self.principal, "client-a", "content")
                    reopened.resume(self.principal, "client-a", 1)
                    await reopened.unpair("client-a", 1, lambda: None)
                    self.assertEqual((await reopened.read()).rows, ())
                finally:
                    await reopened.async_stop()
