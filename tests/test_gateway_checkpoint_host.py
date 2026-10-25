"""Real coordinator/checkpoint composition with isolated files and owned worker barriers."""

import asyncio
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_checkpoint_host import CheckpointHost
from custom_components.vestahome.gateway_checkpoint_store import CheckpointStore
from custom_components.vestahome.gateway_exchange import read_document
from custom_components.vestahome.gateway_identity import ExpectedCheckpoint
from custom_components.vestahome.gateway_identity_owner import CoordinatorOwner
from custom_components.vestahome.gateway_identity_store import IdentityStore
from custom_components.vestahome.gateway_ledger_store import LedgerStore
from custom_components.vestahome.gateway_trusted_review import PairingReviewOwner
from tests import test_gateway_authorization as authorization
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_exchange import REQUEST
from tests.test_gateway_identity import ORIGIN, empty
from tests.test_gateway_ledger import review as pairing_review


class CheckpointHostTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vestahome-checkpoint-host-")
        self.root = Path(self.temporary.name)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()

        async def execute(call):
            self.entered.set()
            await self.release.wait()
            future = self.pool.submit(call)
            async with asyncio.timeout(5):
                while not future.done():
                    await asyncio.sleep(0.001)
            return future.result()

        self.execute = execute
        self.identities = IdentityStore(self.root / "identity", ORIGIN)
        await execute(self.identities.load)
        self.identity = await execute(self.identities.initialize)
        self.store = CheckpointStore(
            self.root / "checkpoint", ORIGIN, self.identity.coordinator, first_use=True
        )
        self.coordinator = None
        self.host = self.make_host(self.store)
        self.owner_key = object()
        self.coordinator = CoordinatorOwner(
            self.identities, self.root / "ledger", execute, self.owner_key, self.host.expected
        )
        self.checkpoint = ExpectedCheckpoint.capture(self.identity, empty(self.identity))

    def make_host(self, store):
        return CheckpointHost(
            store,
            self.execute,
            lambda: self.coordinator.suspend() if self.coordinator else None,
            identity_directory=self.root / "identity",
            ledger_directory=self.root / "ledger",
        )

    async def asyncTearDown(self):
        self.release.set()
        await self.host.async_stop()
        await self.coordinator.async_stop()
        self.pool.shutdown(wait=True)
        self.temporary.cleanup()

    async def save_initial(self):
        await self.host.read()
        await self.host.confirm(self.host.review(self.checkpoint))

    async def test_checkpoint_load_and_confirmation_never_activate_a_coordinator(self):
        with self.assertRaises(ApprovalError):
            self.host.expected()
        with self.assertRaises(ApprovalError):
            await self.coordinator.activate()
        await self.host.read()
        self.assertIsNone(self.host.expected())
        self.assertFalse(self.store.directory.exists())
        await self.host.confirm(self.host.review(self.checkpoint))
        self.assertEqual(self.host.expected(), self.checkpoint)
        with self.assertRaises(ApprovalError):
            self.coordinator.capture_read(self.owner_key)
        await self.coordinator.activate()
        self.coordinator.capture_read(self.owner_key).check()
        await self.host.read()
        with self.assertRaises(ApprovalError):
            self.coordinator.capture_read(self.owner_key)

    async def test_copied_replayed_and_reread_reviews_are_not_confirmation(self):
        await self.host.read()
        review = self.host.review(self.checkpoint)
        with self.assertRaises(ApprovalError):
            await self.host.confirm(replace(review))
        await self.host.read()
        with self.assertRaises(ApprovalError):
            await self.host.confirm(review)
        review = self.host.review(self.checkpoint)
        await self.host.confirm(review)
        with self.assertRaises(ApprovalError):
            await self.host.confirm(review)

    async def test_restart_reload_still_needs_explicit_coordinator_activation(self):
        await self.save_initial()
        await self.coordinator.activate()
        await self.host.async_stop()
        await self.coordinator.async_stop()
        store = CheckpointStore(
            self.store.directory, ORIGIN, self.identity.coordinator, first_use=False
        )
        self.host = self.make_host(store)
        self.coordinator = CoordinatorOwner(
            IdentityStore(self.root / "identity", ORIGIN),
            self.root / "ledger",
            self.execute,
            self.owner_key,
            self.host.expected,
        )
        with self.assertRaises(ApprovalError):
            await self.coordinator.activate()
        await self.host.read()
        with self.assertRaises(ApprovalError):
            self.coordinator.capture_read(self.owner_key)
        await self.coordinator.activate()

    async def test_cancelled_confirmation_retains_worker_and_suppresses_late_publication(self):
        await self.host.read()
        review = self.host.review(self.checkpoint)
        self.entered.clear()
        self.release.clear()
        work = asyncio.create_task(self.host.confirm(review))
        await self.entered.wait()
        work.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await work
        with self.assertRaises(ApprovalError):
            self.host.expected()
        with self.assertRaises(ApprovalError):
            await self.host.read()
        self.release.set()
        async with asyncio.timeout(5):
            while self.host.busy:
                await asyncio.sleep(0.001)
        with self.assertRaises(ApprovalError):
            self.host.expected()
        await self.host.read()
        self.assertEqual(self.host.expected(), self.checkpoint)
        with self.assertRaises(ApprovalError):
            self.coordinator.capture_read(self.owner_key)

    async def test_close_drains_and_prevents_a_second_path_owner_until_completion(self):
        await self.host.read()
        review = self.host.review(self.checkpoint)
        self.entered.clear()
        self.release.clear()
        work = asyncio.create_task(self.host.confirm(review))
        await self.entered.wait()
        with self.assertRaises(ApprovalError):
            self.make_host(self.store)
        closing = asyncio.create_task(self.host.async_stop())
        await asyncio.sleep(0)
        self.assertFalse(closing.done())
        self.release.set()
        await closing
        with self.assertRaises(ApprovalError):
            await work
        self.host = self.make_host(self.store)
        await self.host.read()
        self.assertEqual(self.host.expected(), self.checkpoint)

    async def test_failed_retirement_and_corrupt_read_never_keep_an_old_expectation(self):
        await self.save_initial()
        await self.coordinator.activate()
        with patch.object(self.host, "retire", side_effect=RuntimeError("private")):
            with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
                await self.host.read()
        with self.assertRaises(ApprovalError):
            self.host.expected()
        await self.host.read()
        self.store.path.write_bytes(b"corrupt")
        with self.assertRaises(ApprovalError):
            await self.host.read()
        with self.assertRaises(ApprovalError):
            self.coordinator.capture_read(self.owner_key)

    async def paired_ledger(self, directory, *, token="token-a"):
        store = LedgerStore(directory, ORIGIN, self.identity.coordinator, self.identity.history)
        initial = await self.execute(store.load)
        review = replace(pairing_review(), coordinator=self.identity.coordinator)
        proposed = initial.commit("operation-a", "user-a", token, review)
        await self.execute(lambda: store.save(initial, proposed))
        return store, proposed

    async def reload_owners(self):
        await self.host.async_stop()
        await self.coordinator.async_stop()
        self.store = CheckpointStore(
            self.store.directory, ORIGIN, self.identity.coordinator, first_use=False
        )
        self.host = self.make_host(self.store)
        self.coordinator = CoordinatorOwner(
            IdentityStore(self.root / "identity", ORIGIN),
            self.root / "ledger",
            self.execute,
            self.owner_key,
            self.host.expected,
        )
        await self.host.read()

    async def test_stale_ledger_restore_is_rejected_against_persisted_checkpoint_after_restart(
        self,
    ):
        await self.save_initial()
        ledger, first = await self.paired_ledger(self.root / "ledger")
        await self.host.confirm(self.host.review(ExpectedCheckpoint.capture(self.identity, first)))
        older = ledger.path.read_bytes()
        second = first.retire("operation-a")
        await self.execute(lambda: ledger.save(first, second))
        await self.host.confirm(self.host.review(ExpectedCheckpoint.capture(self.identity, second)))
        await self.coordinator.activate()
        await self.host.async_stop()
        await self.coordinator.async_stop()
        ledger.path.write_bytes(older)
        await self.reload_owners()
        with self.assertRaises(ApprovalError):
            await self.coordinator.activate()
        self.assertEqual(ledger.path.read_bytes(), older)
        self.assertEqual(self.host.expected(), ExpectedCheckpoint.capture(self.identity, second))

    async def test_same_generation_replacement_does_not_rebind_trusted_checkpoint(self):
        await self.save_initial()
        ledger, first = await self.paired_ledger(self.root / "ledger")
        await self.host.confirm(self.host.review(ExpectedCheckpoint.capture(self.identity, first)))
        replacement, alternate = await self.paired_ledger(
            self.root / "other-ledger", token="token-b"
        )
        self.assertEqual(alternate.revision, first.revision)
        await self.host.async_stop()
        await self.coordinator.async_stop()
        ledger.path.write_bytes(replacement.path.read_bytes())
        await self.reload_owners()
        with self.assertRaises(ApprovalError):
            await self.coordinator.activate()
        self.assertEqual(self.host.expected(), ExpectedCheckpoint.capture(self.identity, first))

    async def test_real_checkpoint_reload_and_reactivation_cannot_revive_a_pairing_review(self):
        await self.save_initial()
        await self.coordinator.activate()
        await authorization.AuthorizationTests.asyncSetUp(self)
        self.owner = self.current = self.owner_key
        principal = await authorization.AuthorizationTests.bind(self)
        reviews = PairingReviewOwner(self.coordinator, self.owner_key, self.host.expected)
        try:
            value = json.loads(json.dumps(REQUEST))
            value["coordinator"] = value["request"]["coordinator"] = self.identity.coordinator
            value["history"] = self.identity.history
            value["request"]["revision"] = "0"
            request = read_document(json.dumps(value).encode())

            def capture():
                return reviews.capture(
                    principal,
                    request,
                    scopes=frozenset({"content"}),
                    boards=frozenset({"board-a"}),
                    ledger=empty(self.identity),
                )

            review = capture()
            await self.host.read()
            await self.coordinator.activate()
            with self.assertRaises(ApprovalError):
                reviews.consume(review, principal, request)
            fresh = capture()
            self.assertIs(reviews.consume(fresh, principal, request), fresh)
            self.assertFalse(self.root.joinpath("ledger").exists())
            self.assertEqual(self.registry._registrations, {})
        finally:
            reviews.close()
            principal.close()
            await authorization.AuthorizationTests.asyncTearDown(self)
