"""Current-principal and retained-I/O fences; no HA instance or live tokens."""

import asyncio
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_ledger_host import LedgerHost
from custom_components.vestahome.gateway_ledger_store import LedgerStore
from tests import test_gateway_authorization as authorization
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_ledger import (
    COORDINATOR,
    HISTORY,
    ORIGIN,
    initial,
    paired,
    query,
    review,
    unpaired,
)


class MemoryStore:
    def __init__(self):
        self._initial = initial()
        self.state = paired()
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
        self.identity = (self.owner, COORDINATOR, HISTORY)
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()

        async def execute(call):
            self.entered.set()
            await self.release.wait()
            return call()

        self.host = LedgerHost(
            self.store, execute, self.owner, lambda *identity: identity == self.identity
        )
        await self.host.read()
        self.entered.clear()

    async def asyncTearDown(self):
        self.release.set()
        await self.host.async_stop()
        await authorization.AuthorizationTests.asyncTearDown(self)

    async def test_unpair_receipt_remains_readable_without_registration_or_grant(self):
        state = self.host.state
        removed = await self.host.commit(
            self.principal, "operation-b", review(state, operation="unpair", epoch="1")
        )
        self.assertEqual(removed.state, "unpaired")
        self.assertEqual(self.host.state.approvals.rows, ())
        result = await self.host.lookup(self.principal, query("operation-b"))
        self.assertEqual(result.status, "committed")
        self.assertFalse(hasattr(self.host, "resume"))
        self.assertFalse(hasattr(self.host, "admit"))

    async def test_revoked_principal_denied_before_worker(self):
        self.auth.revoke()
        with self.assertRaises(ApprovalError):
            await self.host.lookup(self.principal, query())
        self.assertFalse(self.entered.is_set())

    async def test_role_and_owner_changes_deny_historical_private_lookup(self):
        for field, value in (("is_active", False), ("is_admin", False)):
            setattr(self.user, field, value)
            with self.assertRaises(ApprovalError):
                await self.host.lookup(self.principal, query())
        self.assertFalse(self.entered.is_set())

    async def test_current_replacement_token_does_not_inherit_old_receipt(self):
        self.token.id = "token-b"
        self.connection.refresh_token_id = "token-b"
        self.user.refresh_tokens = {"token-b": self.token}
        principal = await authorization.AuthorizationTests.bind(self)
        result = await self.host.lookup(principal, query())
        self.assertEqual((result.status, result.review, result.result), ("unknown", None, None))

    async def test_replaced_installation_and_history_deny_before_dispatch(self):
        for identity in (
            (object(), COORDINATOR, HISTORY),
            (self.owner, "other", HISTORY),
            (self.owner, COORDINATOR, "other"),
        ):
            self.identity = identity
            with self.assertRaises(ApprovalError):
                await self.host.lookup(self.principal, query())
        self.assertFalse(self.entered.is_set())

    async def test_revocation_while_lookup_waits_suppresses_private_result(self):
        self.release.clear()
        task = asyncio.create_task(self.host.lookup(self.principal, query()))
        await self.entered.wait()
        self.auth.revoke()
        self.release.set()
        with self.assertRaises(ApprovalError):
            await task
        self.assertFalse(self.host.ready)

    async def test_changed_history_while_commit_waits_suppresses_late_receipt(self):
        self.release.clear()
        state = self.host.state
        task = asyncio.create_task(
            self.host.commit(
                self.principal, "operation-b", review(state, operation="unpair", epoch="1")
            )
        )
        await self.entered.wait()
        self.identity = (self.owner, COORDINATOR, "replaced-history")
        self.release.set()
        with self.assertRaises(ApprovalError):
            await task
        self.assertEqual(self.store.state, unpaired(state))
        self.assertFalse(self.host.ready)
        self.assertEqual(self.store.writes, 1)

    async def test_revocation_after_dispatch_can_commit_but_never_deliver_or_activate(self):
        self.release.clear()
        state = self.host.state
        task = asyncio.create_task(
            self.host.commit(
                self.principal, "operation-b", review(state, operation="unpair", epoch="1")
            )
        )
        await self.entered.wait()
        self.auth.revoke()
        self.release.set()
        with self.assertRaises(ApprovalError):
            await task
        self.assertEqual(self.store.state, unpaired(state))
        self.assertFalse(self.host.ready)

    async def test_cancelled_waiter_retains_worker_and_duplicate_never_reexecutes(self):
        self.release.clear()
        state = self.host.state
        task = asyncio.create_task(
            self.host.commit(
                self.principal, "operation-b", review(state, operation="unpair", epoch="1")
            )
        )
        await self.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.host.busy)
        with self.assertRaises(ApprovalError):
            await self.host.read()
        self.release.set()
        await self.host._pending
        result = await self.host.lookup(self.principal, query("operation-b"))
        self.assertEqual(result.status, "committed")
        with self.assertRaises(ApprovalError):
            await self.host.commit(self.principal, "operation-b", review(self.host.state))
        self.assertEqual(self.store.writes, 1)

    async def test_worker_failure_is_redacted_and_requires_revalidation(self):
        async def fail(_call):
            raise OSError("synthetic-private")

        original, self.host.execute = self.host.execute, fail
        with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
            await self.host.lookup(self.principal, query())
        with self.assertRaises(ApprovalError):
            await self.host.commit(self.principal, "operation-b", review(self.host.state))
        self.host.execute = original
        self.assertEqual((await self.host.lookup(self.principal, query())).status, "committed")

    async def test_stop_during_io_is_retained_and_never_reopens_admission(self):
        self.release.clear()
        task = asyncio.create_task(self.host.lookup(self.principal, query()))
        await self.entered.wait()
        stop = asyncio.create_task(self.host.async_stop())
        await asyncio.sleep(0)
        self.assertTrue(self.host.closed)
        self.release.set()
        await stop
        with self.assertRaises(ApprovalError):
            await task
        self.assertFalse(self.host.ready)

    async def test_real_executor_roundtrip_is_off_loop_and_no_runtime_composition(self):
        await self.host.async_stop()
        with tempfile.TemporaryDirectory(prefix="vestahome-ledger-host-test-") as directory:
            with ThreadPoolExecutor(max_workers=1) as executor:

                async def execute(call):
                    # Socket-free test loop cannot accept thread wake-ups. Only
                    # this test bridge polls; production must use HA's executor.
                    future = executor.submit(call)
                    async with asyncio.timeout(5):
                        while not future.done():
                            await asyncio.sleep(0.001)
                    return future.result()

                store = LedgerStore(Path(directory) / "private", ORIGIN, COORDINATOR, HISTORY)
                self.host = LedgerHost(
                    store, execute, self.owner, lambda *identity: identity == self.identity
                )
                await self.host.read()
                await self.host.commit(self.principal, "operation-a", review())
                self.assertEqual(
                    (await self.host.lookup(self.principal, query())).status, "committed"
                )
                await self.host.async_stop()
        source = (Path(__file__).parents[1] / "custom_components/vestahome/__init__.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("gateway_ledger", source)
