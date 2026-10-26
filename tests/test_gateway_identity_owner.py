"""Offline authoritative owner and independently retained restore expectations."""

import asyncio
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_identity import ExpectedCheckpoint
from custom_components.vestahome.gateway_identity_owner import CoordinatorOwner
from custom_components.vestahome.gateway_identity_store import IdentityStore
from custom_components.vestahome.gateway_ledger_host import LedgerHost
from custom_components.vestahome.gateway_ledger_store import LedgerStore
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_identity import ORIGIN, empty
from tests.test_gateway_ledger import review


class OwnerTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vestahome-identity-owner-test-")
        self.directory = Path(self.temporary.name)
        self.store = IdentityStore(self.directory / "identity", ORIGIN)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.owner_key = object()
        self.expected = None
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()

        async def execute(call):
            self.entered.set()
            await self.release.wait()
            # Test-only bridge; keep the offline gate's socket guard enforced.
            future = self.pool.submit(call)
            async with asyncio.timeout(5):
                while not future.done():
                    await asyncio.sleep(0.001)
            return future.result()

        self.execute = execute
        self.owner = self.make_owner()

    def make_owner(self, **changes):
        return CoordinatorOwner(
            changes.get("store", self.store),
            changes.get("ledger_directory", self.directory / "ledger"),
            self.execute,
            self.owner_key,
            lambda: self.expected,
        )

    async def asyncTearDown(self):
        self.release.set()
        await self.owner.async_stop()
        self.pool.shutdown(wait=True)
        self.temporary.cleanup()

    async def initialize(self):
        record = await self.owner.initialize()
        # Synthetic trusted review input kept outside the stores under test.
        self.expected = ExpectedCheckpoint.capture(record, empty(record))
        return record

    def current(self, record):
        return self.owner.is_current(self.owner_key, record.coordinator, record.history)

    async def test_construction_and_initialize_are_not_admission(self):
        self.assertFalse(self.directory.joinpath("identity").exists())
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        record = await self.initialize()
        self.assertFalse(self.current(record))
        self.assertEqual(await self.owner.activate(), record)
        self.assertTrue(self.current(record))
        self.assertFalse(self.owner.is_current(object(), record.coordinator, record.history))
        self.assertFalse(self.owner.is_current(self.owner_key, "wrong", record.history))
        self.assertTrue(self.current(record))

    async def test_content_read_lease_retires_registered_commit_fence_on_suspend(self):
        from custom_components.vestahome.gateway_commit_fence import CommitFence

        await self.initialize()
        await self.owner.activate()
        lease = self.owner.capture_read(self.owner_key)
        fence = CommitFence(lease.check)
        cleanup = lease.watch_commit(fence)
        self.owner.suspend()
        self.assertFalse(fence._valid)
        with self.assertRaises(ApprovalError):
            lease.check()
        cleanup()
        self.assertEqual(self.owner._commit_fences, set())

    async def test_read_lease_needs_current_owner_and_cannot_survive_reactivation(self):
        with self.assertRaises(ApprovalError):
            self.owner.capture_read(self.owner_key)
        record = await self.initialize()
        await self.owner.activate()
        with self.assertRaises(ApprovalError):
            self.owner.capture_read(object())
        lease = self.owner.capture_read(self.owner_key)
        self.assertEqual(lease.identity, record)
        lease.check()
        self.owner.suspend()
        with self.assertRaises(ApprovalError):
            lease.check()
        await self.owner.activate()
        with self.assertRaises(ApprovalError):
            lease.check()
        self.owner.capture_read(self.owner_key).check()

    async def test_restart_requires_fresh_explicit_validation(self):
        record = await self.initialize()
        await self.owner.activate()
        await self.owner.async_stop()
        self.store = IdentityStore(self.directory / "identity", ORIGIN)
        self.owner = self.make_owner()
        self.assertFalse(self.current(record))
        self.assertEqual(await self.owner.activate(), record)
        self.assertTrue(self.current(record))

    async def test_trusted_management_read_creates_nothing_and_never_activates(self):
        self.assertIsNone(await self.owner.read_identity())
        self.assertFalse(self.store.directory.exists())
        record = await self.initialize()
        await self.owner.activate()
        self.assertEqual(await self.owner.read_identity(), record)
        self.assertFalse(self.current(record))

    async def test_corrupt_identity_or_partial_ledger_revalidation_retires_admission(self):
        record = await self.initialize()
        await self.owner.activate()
        original = self.store.path.read_bytes()
        self.store.path.write_bytes(b"synthetic corrupt private identity")
        with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
            await self.owner.activate()
        self.assertFalse(self.current(record))
        self.store.path.write_bytes(original)
        await self.owner.activate()
        self.directory.joinpath("ledger").mkdir()
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        self.assertFalse(self.current(record))

    async def test_busy_activation_rejects_competing_history_rotation_without_writing(self):
        record = await self.initialize()
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.owner.activate())
        await self.entered.wait()
        with self.assertRaises(ApprovalError):
            await self.owner.rotate_history(record)
        self.release.set()
        await task
        self.assertTrue(self.current(record))

    async def test_validated_identity_is_only_available_under_current_checkpoint(self):
        record = await self.initialize()
        with self.assertRaises(ApprovalError):
            _ = self.owner.validated_identity
        await self.owner.activate()
        self.assertEqual(self.owner.validated_identity, record)
        self.expected = None
        with self.assertRaises(ApprovalError):
            _ = self.owner.validated_identity
        self.assertFalse(self.current(record))

    async def test_missing_identity_after_restart_never_initializes_if_checkpoint_known(self):
        record = await self.initialize()
        await self.owner.async_stop()
        self.store.path.unlink()
        self.store.directory.rmdir()
        self.store = IdentityStore(self.directory / "identity", ORIGIN)
        self.owner = self.make_owner()
        with self.assertRaises(ApprovalError):
            await self.owner.initialize()
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        self.assertFalse(self.store.directory.exists())
        self.assertFalse(self.current(record))

    async def test_existing_metadata_without_expectation_is_not_fresh_first_use(self):
        record = await self.initialize()
        self.expected = None
        with self.assertRaises(ApprovalError):
            await self.owner.initialize()
        self.assertEqual(await self.execute(self.store.load), record)
        self.assertFalse(self.current(record))

    async def test_replaced_checkpoint_immediately_retires_admission_until_explicit_activate(self):
        record = await self.initialize()
        await self.owner.activate()
        original = self.expected
        self.expected = replace(original, ledger_digest="0" * 64)
        self.assertFalse(self.current(record))
        self.expected = original
        self.assertFalse(self.current(record))
        await self.owner.activate()
        self.assertTrue(self.current(record))

    async def test_missing_or_failed_independent_provider_is_not_successful_empty_state(self):
        record = await self.initialize()
        await self.owner.activate()
        original = self.expected
        for bad in (None, object()):
            self.expected = bad
            self.assertFalse(self.current(record))
            with self.assertRaises(ApprovalError):
                await self.owner.activate()
        self.expected = original

        def fail():
            raise OSError("synthetic-private")

        self.owner._expected = fail
        self.assertFalse(self.current(record))
        with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
            await self.owner.activate()

    async def test_checkpoint_with_other_identity_never_rebinds_disk_metadata(self):
        record = await self.initialize()
        other = replace(record, coordinator="other-coordinator")
        self.expected = ExpectedCheckpoint.capture(other, empty(other))
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        self.assertEqual(await self.execute(self.store.load), record)
        self.assertFalse(self.current(record))

    async def test_stale_ledger_restore_is_denied_with_independent_latest_checkpoint(self):
        record = await self.initialize()
        ledger_store = LedgerStore(
            self.directory / "ledger", ORIGIN, record.coordinator, record.history
        )
        first = empty(record)
        document = replace(review(), coordinator=record.coordinator)
        proposed = first.commit("operation-a", "user-a", "token-a", document)

        def save():
            ledger_store.load()
            ledger_store.save(first, proposed)

        await self.execute(save)
        before = ledger_store.path.read_bytes()
        retired = proposed.retire("operation-a")
        await self.execute(lambda: ledger_store.save(proposed, retired))
        self.expected = ExpectedCheckpoint.capture(record, retired)
        await self.owner.activate()
        self.owner.suspend()
        ledger_store.path.write_bytes(before)
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        self.assertFalse(self.current(record))

    async def test_same_generation_replaced_ledger_is_denied_by_digest(self):
        record = await self.initialize()
        state = empty(record)
        document = replace(review(), coordinator=record.coordinator)
        expected = state.commit("operation-a", "user-a", "token-a", document)
        altered = state.commit("operation-a", "user-a", "token-b", document)
        ledger_store = LedgerStore(
            self.directory / "ledger", ORIGIN, record.coordinator, record.history
        )

        def save():
            ledger_store.load()
            ledger_store.save(state, altered)

        await self.execute(save)
        self.expected = ExpectedCheckpoint.capture(record, expected)
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        self.assertFalse(self.current(record))

    async def test_missing_mutated_ledger_after_restart_cannot_be_replaced_by_empty(self):
        record = await self.initialize()
        self.expected = ExpectedCheckpoint.capture(
            record,
            empty(record).commit(
                "operation-a",
                "user-a",
                "token-a",
                replace(review(), coordinator=record.coordinator),
            ),
        )
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        self.assertFalse(self.directory.joinpath("ledger").exists())

    async def test_history_rotation_closes_admission_and_old_checkpoint_never_reactivates(self):
        record = await self.initialize()
        await self.owner.activate()
        rotated = await self.owner.rotate_history(record)
        self.assertFalse(self.current(record))
        self.assertFalse(self.current(rotated))
        self.assertEqual(rotated.coordinator, record.coordinator)
        self.assertNotEqual(rotated.history, record.history)
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        self.expected = ExpectedCheckpoint.capture(rotated, empty(rotated))
        await self.owner.activate()
        self.assertTrue(self.current(rotated))

    async def test_history_rotation_never_reinterprets_old_nonempty_ledger(self):
        record = await self.initialize()
        first = empty(record)
        proposed = first.commit(
            "operation-a", "user-a", "token-a", replace(review(), coordinator=record.coordinator)
        )
        ledger_store = LedgerStore(
            self.directory / "ledger", ORIGIN, record.coordinator, record.history
        )

        def save():
            ledger_store.load()
            ledger_store.save(first, proposed)

        await self.execute(save)
        self.expected = ExpectedCheckpoint.capture(record, proposed)
        await self.owner.activate()
        old_bytes = ledger_store.path.read_bytes()
        rotated = await self.owner.rotate_history(record)
        self.expected = ExpectedCheckpoint.capture(rotated, empty(rotated))
        with self.assertRaises(ApprovalError):
            await self.owner.activate()
        self.assertEqual(ledger_store.path.read_bytes(), old_bytes)

    async def test_stale_rotation_review_does_not_write(self):
        record = await self.initialize()
        with self.assertRaises(ApprovalError):
            await self.owner.rotate_history(replace(record, revision=2))
        self.assertEqual(await self.execute(self.store.load), record)

    async def test_duplicate_path_owner_and_aliases_are_denied_until_stopped(self):
        with self.assertRaises(ApprovalError):
            self.make_owner()
        with self.assertRaises(ApprovalError):
            self.make_owner(ledger_directory=self.directory / "ledger" / ".")
        with self.assertRaises(ApprovalError):
            self.make_owner(ledger_directory="relative-ledger")
        with self.assertRaises(ApprovalError):
            self.make_owner(ledger_directory=self.store.directory)
        await self.owner.async_stop()
        self.owner = self.make_owner()

    async def test_same_installation_cannot_bypass_owner_reservation_with_new_directories(self):
        other_store = IdentityStore(self.directory / "other-identity", ORIGIN)
        with self.assertRaises(ApprovalError):
            self.make_owner(store=other_store, ledger_directory=self.directory / "other-ledger")
        await self.owner.async_stop()
        self.owner = self.make_owner(
            store=other_store, ledger_directory=self.directory / "other-ledger"
        )

    async def test_cancelled_activation_never_activates_late_completion(self):
        record = await self.initialize()
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.owner.activate())
        await self.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.owner.busy)
        with self.assertRaises(ApprovalError):
            self.make_owner()
        self.release.set()
        await self.owner._pending
        self.assertFalse(self.current(record))
        await self.owner.activate()
        self.assertTrue(self.current(record))

    async def test_cancelled_first_use_retains_write_but_does_not_activate(self):
        self.release.clear()
        task = asyncio.create_task(self.owner.initialize())
        await self.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.release.set()
        record = await self.owner._pending
        self.assertEqual(await self.execute(self.store.load), record)
        self.assertFalse(self.current(record))

    async def test_suspension_or_checkpoint_change_during_load_prevents_activation(self):
        record = await self.initialize()
        for change in (lambda: self.owner.suspend(), lambda: setattr(self, "expected", None)):
            self.entered.clear()
            self.release.clear()
            task = asyncio.create_task(self.owner.activate())
            await self.entered.wait()
            change()
            self.release.set()
            with self.assertRaises(ApprovalError):
                await task
            self.assertFalse(self.current(record))

    async def test_stop_retains_path_ownership_until_worker_drains(self):
        await self.initialize()
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.owner.activate())
        await self.entered.wait()
        stop = asyncio.create_task(self.owner.async_stop())
        await asyncio.sleep(0)
        with self.assertRaises(ApprovalError):
            self.make_owner()
        self.release.set()
        await stop
        with self.assertRaises(ApprovalError):
            await task
        self.owner = self.make_owner()

    async def test_trusted_predicate_can_fence_retained_ledger_read_without_grants(self):
        record = await self.initialize()
        await self.owner.activate()
        ledger_store = LedgerStore(
            self.directory / "ledger", ORIGIN, record.coordinator, record.history
        )
        host = LedgerHost(ledger_store, self.execute, self.owner_key, self.owner.is_current)
        try:
            await host.read()
            self.owner.suspend()
            with self.assertRaises(ApprovalError):
                await host.read()
        finally:
            await host.async_stop()

    async def test_no_setup_or_production_checkpoint_source_composed(self):
        source = (Path(__file__).parents[1] / "custom_components/vestahome/__init__.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("gateway_identity", source)
