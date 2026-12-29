"""Guarded commit/recovery with real stores, synthetic HA and owned worker barriers."""

import asyncio
import json
import shutil
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import patch

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_checkpoint_store import CheckpointStore
from custom_components.vestahome.gateway_commit_checkpoint import CommitCheckpoint
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.gateway_commit_store import CommitCheckpointStore
from custom_components.vestahome.gateway_exchange import read_document
from custom_components.vestahome.gateway_guarded_ledger import GuardedLedgerHost
from custom_components.vestahome.gateway_identity import ExpectedCheckpoint
from custom_components.vestahome.gateway_identity_owner import CoordinatorOwner
from custom_components.vestahome.gateway_identity_store import IdentityStore
from custom_components.vestahome.gateway_ledger_store import LedgerStore
from custom_components.vestahome.gateway_trusted_review import PairingReviewOwner
from tests import test_gateway_authorization as authorization
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_exchange import REQUEST
from tests.test_gateway_identity import ORIGIN, empty, identity
from tests.test_gateway_ledger import paired


class CommitCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.before = ExpectedCheckpoint.capture(identity(), empty())
        self.after = ExpectedCheckpoint.capture(identity(), paired())
        self.seed = CommitCheckpoint(ORIGIN, identity().coordinator).seed(self.before)
        self.pending = self.seed.prepare(self.before, self.after)

    def test_private_strict_roundtrip_and_exact_transitions(self):
        for record in (self.seed, self.pending, self.pending.settle(self.after)):
            self.assertEqual(CommitCheckpoint.decode(record.encode()), record)
            self.assertNotIn(identity().coordinator, repr(record))
        for change in (
            lambda: self.pending.settle(self.before),
            lambda: self.seed.seed(self.before),
            lambda: self.seed.prepare(self.after, self.after),
            lambda: self.seed.prepare(self.before, None),
            lambda: self.seed.prepare(self.before, self.before),
            lambda: self.pending.prepare(self.before, self.after),
            lambda: self.seed.settle(self.before),
            lambda: self.pending.settle(replace(self.after, ledger_digest="a" * 64)),
            lambda: self.seed.prepare(self.before, replace(self.after, ledger_generation=2)),
            lambda: self.seed.prepare(
                self.before, replace(self.after, identity=replace(identity(), history="foreign"))
            ),
        ):
            with self.assertRaises(ApprovalError):
                change()

    def test_invalid_json_and_scalar_types_fail_closed(self):
        value = json.loads(self.pending.encode())
        for document in (
            value | {"version": True},
            value | {"extra": 1},
            value | {"revision": True},
            value | {"pending": {}},
            value | {"checkpoint": None},
        ):
            with self.assertRaises(ApprovalError):
                CommitCheckpoint.decode(json.dumps(document))
        for payload in ('{"version":1,"version":1}', '{"x":NaN}', "[" * 10000, " " * 8193):
            with self.assertRaises(ApprovalError):
                CommitCheckpoint.decode(payload)

    def test_store_requires_known_first_use_and_distinct_format(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-guarded-store-") as directory:
            root = Path(directory)
            store = CommitCheckpointStore(
                root / "checkpoint", ORIGIN, identity().coordinator, first_use=True
            )
            initial = store.load()
            self.assertFalse(store.directory.exists())
            self.assertEqual(store.save(initial, self.seed), self.seed)
            prepared = store.save(self.seed, self.pending)
            competitor = CommitCheckpointStore(
                store.directory, ORIGIN, identity().coordinator, first_use=False
            )
            competitor.load()
            self.assertEqual(store.settle(prepared, lambda: self.after).checkpoint, self.after)
            with self.assertRaises(ApprovalError):
                competitor.settle(prepared, lambda: self.before)
            with self.assertRaises(ApprovalError):
                CommitCheckpointStore(
                    root / "missing", ORIGIN, identity().coordinator, first_use=False
                ).load()

    def test_existing_checkpoint_format_is_neither_migrated_nor_overwritten(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-guarded-format-") as directory:
            path = Path(directory) / "checkpoint"
            original = CheckpointStore(path, ORIGIN, identity().coordinator, first_use=True)
            initial = original.load()
            original.save(initial, initial.advance(self.before))
            payload = original.path.read_bytes()
            replacement = CommitCheckpointStore(
                path, ORIGIN, identity().coordinator, first_use=True
            )
            with self.assertRaises(ApprovalError):
                replacement.load()
            self.assertEqual(original.path.read_bytes(), payload)
            self.assertFalse(replacement.path.exists())


class PollingWorkerLoop(SocketFreeTestLoop):
    """Exercise the real thread-safe callback queue without a wake-up socket.

    The owned executor bridge polls at 1ms, so queued callbacks are processed
    under a bounded timer rather than a self-pipe. No production API is mocked.
    """

    def _write_to_self(self):
        pass

    @staticmethod
    async def wait_for_storage(future, *, timeout=30):
        """Bound the socket-free test bridge independently of production fences."""
        async with asyncio.timeout(timeout):
            while not future.done():
                await asyncio.sleep(0.001)
        return future.result()


class GuardedLedgerTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        await authorization.AuthorizationTests.asyncSetUp(self)
        self.principal = await authorization.AuthorizationTests.bind(self)
        self.temporary = tempfile.TemporaryDirectory(prefix="vestahome-guarded-ledger-")
        self.root = Path(self.temporary.name)
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()
        self.worker_entered, self.worker_release = Event(), Event()
        self.worker_release.set()

        async def execute(call):
            self.entered.set()
            await self.release.wait()
            return await PollingWorkerLoop.wait_for_storage(self.pool.submit(call))

        self.execute = execute
        self.identities = IdentityStore(self.root / "identity", ORIGIN)
        await execute(self.identities.load)
        self.identity = await execute(self.identities.initialize)
        self.ledger = LedgerStore(
            self.root / "ledger", ORIGIN, self.identity.coordinator, self.identity.history
        )
        self.checkpoints = self.make_store(first_use=True)
        self.coordinator = CoordinatorOwner(
            self.identities,
            self.ledger.directory,
            execute,
            self.owner,
            lambda: self.host.expected(),
        )
        self.before = ExpectedCheckpoint.capture(self.identity, empty(self.identity))
        initial = await execute(self.checkpoints.load)
        await execute(lambda: self.checkpoints.save(initial, initial.seed(self.before)))
        self.host = self.make_host()
        await self.host.read()
        self.assertEqual(self.host.expected(), self.before)
        await self.coordinator.activate()
        self.reviews = PairingReviewOwner(self.coordinator, self.owner, self.host.expected)
        value = json.loads(json.dumps(REQUEST))
        value["coordinator"] = value["request"]["coordinator"] = self.identity.coordinator
        value["history"] = self.identity.history
        value["request"]["revision"] = "0"
        self.request = read_document(json.dumps(value).encode())

    def make_store(self, *, first_use):
        return CommitCheckpointStore(
            self.root / "checkpoint", ORIGIN, self.identity.coordinator, first_use=first_use
        )

    def make_host(self):
        return GuardedLedgerHost(
            self.checkpoints,
            self.ledger,
            self.coordinator,
            self.execute,
            self.owner,
            self.registry.close,
        )

    async def asyncTearDown(self):
        self.release.set()
        self.worker_release.set()
        await self.host.async_stop()
        await self.coordinator.async_stop()
        self.reviews.close()
        self.pool.shutdown(wait=True)
        self.temporary.cleanup()
        await authorization.AuthorizationTests.asyncTearDown(self)

    def capture(self):
        return self.reviews.capture(
            self.principal,
            self.request,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
            ledger=empty(self.identity),
        )

    async def commit(self, review=None):
        return await self.host.commit(
            self.reviews, self.principal, review or self.capture(), self.request
        )

    async def worker_wait(self):
        async with asyncio.timeout(5):
            while not self.worker_entered.is_set():
                await asyncio.sleep(0.001)

    def pause(self):
        self.worker_entered.set()
        if not self.worker_release.wait(5):
            raise ApprovalError()

    async def test_explicit_commit_updates_both_hashes_without_runtime_activation(self):
        result = await self.commit()
        self.assertEqual(result.state, "approved")
        ledger = await self.execute(self.ledger.load)
        self.assertEqual(len(ledger.receipts), 1)
        self.assertEqual(self.host.expected(), ExpectedCheckpoint.capture(self.identity, ledger))
        self.assertEqual(self.registry._registrations, {})
        with self.assertRaises(ApprovalError):
            self.coordinator.capture_read(self.owner)
        await self.coordinator.activate()
        with self.assertRaises(GatewayAuthorizationError):
            self.registry.admit(self.principal, "client-a", "content")

    async def test_copied_and_replayed_review_cannot_write(self):
        review = self.capture()
        with self.assertRaises(ApprovalError):
            await self.commit(replace(review))
        with self.assertRaises(ApprovalError):
            await self.commit(review)
        self.assertFalse(self.ledger.directory.exists())

    async def test_unpair_commits_exact_original_epoch_and_retains_both_receipts(self):
        await self.commit()
        await self.coordinator.activate()
        ledger = await self.execute(self.ledger.load)
        request = replace(
            self.request,
            operation_id="operation-unpair",
            request=replace(self.request.request, operation="unpair", epoch="1", revision="1"),
        )
        review = self.reviews.capture(
            self.principal,
            request,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
            ledger=ledger,
        )
        result = await self.host.commit(self.reviews, self.principal, review, request)
        self.assertEqual(result.state, "unpaired")
        self.assertEqual(result.epoch, "1")
        final = await self.execute(self.ledger.load)
        self.assertEqual(final.approvals.rows, ())
        self.assertEqual(len(final.receipts), 2)
        self.assertEqual(self.host.expected(), ExpectedCheckpoint.capture(self.identity, final))

    async def test_cancelled_caller_cannot_begin_or_capture_a_new_ledger_operation(self):
        reviewed = self.capture()
        self.entered.clear()

        async def cancelled():
            asyncio.current_task().cancel()
            with self.assertRaises(ApprovalError):
                self.host.capture_record()
            with self.assertRaises(ApprovalError):
                await self.commit(reviewed)
            await asyncio.sleep(0)

        with self.assertRaises(asyncio.CancelledError):
            await asyncio.create_task(cancelled())
        self.assertFalse(self.entered.is_set())
        self.assertEqual(self.host.expected(), self.before)

    async def test_worker_boundary_rechecks_principal_on_loop(self):
        original = self.ledger.save
        self.worker_release.clear()

        def save(*args, **kwargs):
            self.pause()
            return original(*args, **kwargs)

        with patch.object(self.ledger, "save", save):
            task = asyncio.create_task(self.commit())
            await self.worker_wait()
            self.auth.revoke()
            self.worker_release.set()
            with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
                await task
        self.assertIsNotNone((await self.host.read()).pending)
        with self.assertRaises(ApprovalError):
            self.host.expected()

    async def test_expiry_and_owner_change_before_precommit_are_rechecked(self):
        for kind in ("expiry", "owner", "suspend"):
            with self.subTest(kind=kind):
                lease = self.coordinator.begin_commit(self.owner)

                def check(lease=lease):
                    self.principal.check_owner(self.owner)
                    lease.check()

                fence = CommitFence(check)
                if kind == "expiry":
                    self.clock = 1200
                elif kind == "owner":
                    self.current = None
                else:
                    self.coordinator.suspend()
                with self.assertRaises(ApprovalError):
                    await self.execute(fence.claim)
                self.clock, self.current = 1000, self.owner
                # Invalid principals never revive: bind a fresh synthetic session.
                self.principal = await authorization.AuthorizationTests.bind(self)
                await self.coordinator.activate()

    async def test_lost_ledger_commit_recovers_original_receipt_without_replay(self):
        original = self.ledger._commit

        def lost(connection):
            original(connection)
            raise sqlite3.OperationalError("synthetic-private-fault")

        review = self.capture()
        with patch.object(self.ledger, "_commit", lost):
            with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
                await self.commit(review)
        pending = await self.host.read()
        self.assertIsNotNone(pending.pending)
        with patch.object(self.ledger, "save", side_effect=AssertionError("must not replay")):
            await self.host.recover()
        self.assertEqual(self.host.expected(), pending.pending)
        ledger = await self.execute(self.ledger.load)
        self.assertEqual(len(ledger.receipts), 1)
        self.assertEqual(ledger.receipts[0].review, review.review)
        with self.assertRaises(ApprovalError):
            await self.commit(review)

    async def test_lost_checkpoint_settlement_recovers_without_another_write(self):
        original = self.checkpoints._commit
        calls = 0

        def lost(connection):
            nonlocal calls
            calls += 1
            original(connection)
            if calls == 2:
                raise sqlite3.OperationalError("synthetic lost final reply")

        with patch.object(self.checkpoints, "_commit", lost), self.assertRaises(ApprovalError):
            await self.commit()
        with patch.object(self.ledger, "save", side_effect=AssertionError("must not replay")):
            await self.host.recover()
        self.assertEqual(self.host.expected().ledger_generation, 1)
        self.assertEqual(self.registry._registrations, {})

    async def test_crash_after_prepare_cannot_bless_before_hash_after_restart(self):
        with patch.object(self.checkpoints, "settle", side_effect=ApprovalError()):
            with self.assertRaises(ApprovalError):
                await self.commit()
        await self.host.async_stop()
        self.checkpoints = self.make_store(first_use=False)
        self.host = self.make_host()
        with self.assertRaises(ApprovalError):
            self.host.expected()
        await self.host.read()
        with self.assertRaises(ApprovalError):
            await self.coordinator.activate()
        with patch.object(self.ledger, "save", side_effect=AssertionError("must not replay")):
            with self.assertRaises(ApprovalError):
                await self.host.recover()
        with self.assertRaises(ApprovalError):
            self.host.expected()
        self.assertIsNotNone((await self.host.read()).pending)
        self.assertFalse(self.ledger.directory.exists())

    async def test_foreign_same_generation_ledger_cannot_settle_pending_intent(self):
        review = self.capture()
        with patch.object(self.checkpoints, "settle", side_effect=ApprovalError()):
            with self.assertRaises(ApprovalError):
                await self.commit(review)
        other = review.expected_ledger.commit(
            self.request.operation_id, review.user, "token-b", review.review
        )
        await self.execute(self.ledger.load)
        await self.execute(lambda: self.ledger.save(review.expected_ledger, other))
        with self.assertRaises(ApprovalError):
            await self.host.recover()
        self.assertIsNotNone((await self.host.read()).pending)

    async def test_cancelled_waiter_retains_worker_and_suppresses_late_delivery(self):
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.commit())
        await self.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.host.busy)
        with self.assertRaises(ApprovalError):
            await self.host.recover()
        self.release.set()
        await self.host._pending
        with self.assertRaises(ApprovalError):
            self.host.expected()
        self.assertEqual(self.registry._registrations, {})

    async def test_close_retains_path_until_actual_worker_finishes(self):
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.commit())
        await self.entered.wait()
        stop = asyncio.create_task(self.host.async_stop())
        await asyncio.sleep(0)
        with self.assertRaises(ApprovalError):
            self.make_host()
        self.release.set()
        with self.assertRaises(ApprovalError):
            await task
        await stop

    async def test_post_commit_revocation_hides_result_but_keeps_original_receipt(self):
        original = self.ledger._commit
        self.worker_release.clear()

        def commit(connection):
            original(connection)
            self.pause()

        with patch.object(self.ledger, "_commit", commit):
            task = asyncio.create_task(self.commit())
            await self.worker_wait()
            self.auth.revoke()
            self.worker_release.set()
            with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
                await task
        await self.host.recover()
        self.assertEqual(self.host.expected().ledger_generation, 1)
        self.assertEqual(len((await self.execute(self.ledger.load)).receipts), 1)

    async def test_fence_is_one_shot_bounded_and_off_loop_only(self):
        fence = CommitFence(lambda: self.principal.check_owner(self.owner))
        with self.assertRaises(ApprovalError):
            fence.claim()
        await self.execute(fence.claim)
        with self.assertRaises(ApprovalError):
            await self.execute(fence.claim)
        expired = CommitFence(lambda: None, seconds=0)
        with self.assertRaises(ApprovalError):
            await self.execute(expired.claim)

    async def test_revocation_after_sql_update_prevents_commit_and_keeps_partial_first_use(self):
        original = self.ledger._write
        self.worker_release.clear()

        def update(connection, payload):
            original(connection, payload)
            self.pause()

        with (
            patch.object(self.ledger, "_write", update),
            patch.object(
                self.ledger, "_commit", side_effect=AssertionError("commit must not run")
            ) as commit,
        ):
            task = asyncio.create_task(self.commit())
            await self.worker_wait()
            self.auth.revoke()
            self.worker_release.set()
            with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
                await task
            commit.assert_not_called()
        # A failed first native initialization is not silently reset to absence.
        payload = self.ledger.path.read_bytes()
        with self.assertRaises(ApprovalError):
            await self.host.recover()
        self.assertEqual(self.ledger.path.read_bytes(), payload)
        self.assertIsNotNone((await self.host.read()).pending)

    async def test_checkpoint_writer_lock_blocks_competing_recovery_while_ledger_commits(self):
        original = self.ledger._commit
        self.worker_release.clear()

        def commit(connection):
            original(connection)
            self.pause()

        with patch.object(self.ledger, "_commit", commit):
            task = asyncio.create_task(self.commit())
            try:
                await self.worker_wait()
                other = self.make_store(first_use=False)
                prepared = await self.execute(other.load)
                with self.assertRaises(ApprovalError):
                    await self.execute(lambda: other.settle(prepared, lambda: prepared.pending))
            finally:
                self.worker_release.set()
                await task
        self.assertEqual(self.host.expected().ledger_generation, 1)

    async def test_cancellation_after_ledger_commit_retains_receipt_and_checkpoint(self):
        original = self.ledger._commit
        self.worker_release.clear()

        def commit(connection):
            original(connection)
            self.pause()

        with patch.object(self.ledger, "_commit", commit):
            task = asyncio.create_task(self.commit())
            await self.worker_wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(self.host.busy)
            self.worker_release.set()
            await self.host._pending
        with self.assertRaises(ApprovalError):
            self.host.expected()
        await self.host.recover()
        self.assertEqual(self.host.expected().ledger_generation, 1)
        self.assertEqual(len((await self.execute(self.ledger.load)).receipts), 1)
        self.assertEqual(self.principal._commit_fences, set())
        self.assertEqual(self.coordinator._commit_fences, set())

    async def test_lost_preparation_commit_never_dispatches_ledger_write(self):
        original = self.checkpoints._commit

        def lost(connection):
            original(connection)
            raise sqlite3.OperationalError("lost preparation reply")

        with (
            patch.object(self.checkpoints, "_commit", lost),
            patch.object(
                self.ledger, "save", side_effect=AssertionError("no ledger dispatch")
            ) as save,
        ):
            with self.assertRaises(ApprovalError):
                await self.commit()
            save.assert_not_called()
        with self.assertRaises(ApprovalError):
            await self.host.recover()
        self.assertIsNotNone((await self.host.read()).pending)

    async def test_principal_deadline_is_conservative_and_cannot_be_extended(self):
        self.token.expire_at = self.clock + 0.05
        started = time.monotonic()
        deadline = self.principal.commit_deadline()
        self.assertLessEqual(deadline, time.monotonic() + 0.05)
        self.assertGreaterEqual(deadline, started)
        fence = CommitFence(lambda: None, deadline=deadline)
        fence.limit(time.monotonic() + 20)
        self.assertEqual(fence._deadline, deadline)
        for invalid in (True, float("nan"), float("inf"), -1):
            with self.assertRaises(ApprovalError):
                CommitFence(lambda: None, seconds=invalid)
        with patch.object(self.principal, "_now", side_effect=(self.clock, float("nan"))):
            with self.assertRaises(GatewayAuthorizationError):
                self.principal.commit_deadline()

    async def test_retirement_failure_blocks_io_and_removes_fence_observers(self):
        self.host.retire_grants = lambda: (_ for _ in ()).throw(ValueError("synthetic-private"))
        with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
            await self.commit()
        self.assertFalse(self.ledger.directory.exists())
        self.assertEqual(self.principal._commit_fences, set())
        self.assertEqual(self.coordinator._commit_fences, set())
        with self.assertRaises(ApprovalError):
            self.host.expected()

    async def test_restored_before_hash_after_unpair_cannot_resurrect_old_approval(self):
        await self.commit()
        old_payload = self.ledger.path.read_bytes()
        await self.coordinator.activate()
        ledger = await self.execute(self.ledger.load)
        request = replace(
            self.request,
            operation_id="operation-unpair",
            request=replace(self.request.request, operation="unpair", epoch="1", revision="1"),
        )
        review = self.reviews.capture(
            self.principal,
            request,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
            ledger=ledger,
        )
        original = self.ledger._commit

        def lost(connection):
            original(connection)
            raise sqlite3.OperationalError("lost committed unpair reply")

        with patch.object(self.ledger, "_commit", lost), self.assertRaises(ApprovalError):
            await self.host.commit(self.reviews, self.principal, review, request)
        # Simulate fresh store objects after restart, with a stale ledger restore
        # but the independent prepared checkpoint retained. Never use real files.
        await self.host.async_stop()
        await self.coordinator.async_stop()
        self.ledger.path.write_bytes(old_payload)
        self.ledger = LedgerStore(
            self.root / "ledger", ORIGIN, self.identity.coordinator, self.identity.history
        )
        self.checkpoints = self.make_store(first_use=False)
        self.coordinator = CoordinatorOwner(
            self.identities,
            self.ledger.directory,
            self.execute,
            self.owner,
            lambda: self.host.expected(),
        )
        self.host = self.make_host()
        with self.assertRaises(ApprovalError):
            await self.host.recover()
        self.assertIsNotNone((await self.host.read()).pending)
        with self.assertRaises(ApprovalError):
            await self.coordinator.activate()
        self.assertEqual(self.ledger.path.read_bytes(), old_payload)
        self.assertEqual(self.registry._registrations, {})

    async def _unpair_for_restore(self):
        await self.coordinator.activate()
        ledger = await self.execute(self.ledger.load)
        request = replace(
            self.request,
            operation_id="operation-restore-unpair",
            request=replace(self.request.request, operation="unpair", epoch="1", revision="1"),
        )
        review = self.reviews.capture(
            self.principal,
            request,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
            ledger=ledger,
        )
        await self.host.commit(self.reviews, self.principal, review, request)
        return await self.execute(self.ledger.load)

    async def _restore_closed_stores(self):
        # This is an explicit closed-folder test copy, never a live SQLite backup
        # or an independence claim about production backup/restore placement.
        await self.host.async_stop()
        await self.coordinator.async_stop()
        self.reviews.close()
        restored = self.root / "restored"
        for name in ("identity", "ledger", "checkpoint"):
            shutil.copytree(self.root / name, restored / name)
        self.root = restored
        self.identities = IdentityStore(self.root / "identity", ORIGIN)
        self.ledger = LedgerStore(
            self.root / "ledger", ORIGIN, self.identity.coordinator, self.identity.history
        )
        self.checkpoints = self.make_store(first_use=False)
        self.coordinator = CoordinatorOwner(
            self.identities,
            self.ledger.directory,
            self.execute,
            self.owner,
            lambda: self.host.expected(),
        )
        self.host = self.make_host()

    async def test_closed_restore_preserves_unpair_receipts_without_resuming_grants(self):
        await self.commit()
        ledger = await self._unpair_for_restore()
        expected = self.host.expected()
        original = self.ledger.path.read_bytes()
        checkpoint = self.checkpoints.path.read_bytes()
        await self._restore_closed_stores()
        with self.assertRaises(ApprovalError):
            await self.coordinator.activate()
        await self.host.read()
        with self.assertRaises(ApprovalError):
            self.coordinator.capture_read(self.owner)
        await self.coordinator.activate()
        self.assertEqual(await self.execute(self.ledger.load), ledger)
        self.assertEqual(self.host.expected(), expected)
        self.assertEqual(len(ledger.receipts), 2)
        self.assertEqual(self.ledger.path.read_bytes(), original)
        self.assertEqual(self.checkpoints.path.read_bytes(), checkpoint)
        with self.assertRaises(GatewayAuthorizationError):
            self.registry.admit(self.principal, "client-a", "content")
        self.assertEqual(self.registry._registrations, {})

    async def test_settled_restore_mismatch_never_repairs_or_admits_after_restart(self):
        await self.commit()
        older = {
            "ledger": self.ledger.path.read_bytes(),
            "checkpoint": self.checkpoints.path.read_bytes(),
        }
        await self._unpair_for_restore()
        latest = {
            "ledger": self.ledger.path.read_bytes(),
            "checkpoint": self.checkpoints.path.read_bytes(),
        }
        for restored_part in ("ledger", "checkpoint"):
            with self.subTest(restored_part=restored_part):
                await self._restore_closed_stores()
                self.ledger.path.write_bytes(latest["ledger"])
                self.checkpoints.path.write_bytes(latest["checkpoint"])
                paths = {"ledger": self.ledger.path, "checkpoint": self.checkpoints.path}
                paths[restored_part].write_bytes(older[restored_part])
                await self.host.read()
                with self.assertRaises(ApprovalError):
                    await self.coordinator.activate()
                with self.assertRaises(ApprovalError):
                    self.coordinator.capture_read(self.owner)
                for name, path in paths.items():
                    self.assertEqual(
                        path.read_bytes(), older[name] if name == restored_part else latest[name]
                    )
                self.assertEqual(self.registry._registrations, {})

    async def test_known_checkpoint_missing_after_restore_is_not_first_use(self):
        await self.commit()
        ledger = self.ledger.path.read_bytes()
        await self._restore_closed_stores()
        self.checkpoints.path.unlink()
        with self.assertRaises(ApprovalError):
            await self.host.read()
        with self.assertRaises(ApprovalError):
            await self.coordinator.activate()
        self.assertFalse(self.checkpoints.path.exists())
        self.assertEqual(self.ledger.path.read_bytes(), ledger)
        self.assertEqual(self.registry._registrations, {})
