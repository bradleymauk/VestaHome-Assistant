"""Portable settings and actual private SQLite over synthetic disposable data."""

import asyncio
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.board_provisioning_host import BoardProvisioningHost
from custom_components.vestahome.domain import shared_settings
from custom_components.vestahome.domain.shared_settings import (
    SharedSettings,
    SharedSettingsError,
    actor,
    identity,
)
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import FILENAME, MARKER, SharedSettingsStore
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_guarded_ledger import PollingWorkerLoop

CONTEXT = tuple(
    f"{digit * 8}-{digit * 4}-4{digit * 3}-8{digit * 3}-{digit * 12}" for digit in "123"
)
BOARD = "44444444-4444-4444-8444-444444444444"
ZONES = frozenset({"America/New_York", "UTC"})
BOARDS = frozenset({BOARD})


def initial():
    return SharedSettings(
        json.dumps(
            {
                "version": 1,
                "coordinator": CONTEXT[0],
                "history": CONTEXT[1],
                "collection": CONTEXT[2],
                "revision": "1",
                "appearances": [{"board": BOARD, "appearance": "Black"}],
                "preferred": BOARD,
                "quiet_hours": {
                    "enabled": False,
                    "time_zone": "America/New_York",
                    "days": [
                        {"day": day, "enabled": True, "start_minute": 1230, "end_minute": 420}
                        for day in range(7)
                    ],
                },
            }
        ).encode()
    )


def next_state(before, **changes):
    value = before.document()
    value["revision"] = str(before.revision + 1)
    value["quiet_hours"]["enabled"] = not value["quiet_hours"]["enabled"]
    value.update(changes)
    return SharedSettings(json.dumps(value).encode())


def profile_state(before=None, *, collection=None):
    value = (before or initial()).document()
    value["version"] = 2
    value.pop("appearances", None)
    value["boards"] = [
        {
            "board": BOARD,
            "board_id": "hardware-44444444-4444-4444-8444-444444444444",
            "name": "Synthetic board",
            "location": "Living room",
            "device_type": "Flagship",
            "provider": "Local",
            "endpoint": "http://board.synthetic.invalid:7000",
            "appearance": "Black",
            "special_bit": "Heart",
        }
    ]
    if collection is not None:
        value["collection"] = collection
    return SharedSettings(json.dumps(value).encode())


class Permit:
    def __init__(self):
        self.valid = True
        self.claimed = False

    def claim(self):
        if not self.valid or self.claimed:
            raise SharedSettingsError("unauthorized")
        self.claimed = True

    def retire(self):
        self.valid = False


class SharedSettingsCache:
    """Model a receiving client for wire-contract tests, outside the HA package."""

    def __init__(self, context, is_current):
        if type(context) is not tuple or len(context) != 3 or not callable(is_current):
            raise SharedSettingsError()
        self.context = (actor(context[0]), actor(context[1]), identity(context[2]))
        self.is_current = is_current
        self.current = None
        self.offline = True

    def disconnect(self):
        self.offline = True

    def _current(self):
        try:
            return self.is_current() is True
        except Exception:
            # A failing host predicate cannot preserve write admission or leak details.
            return False

    def refresh(self, raw):
        self.disconnect()
        if not self._current():
            raise SharedSettingsError("shared_settings_offline")
        proposed = SharedSettings(raw)
        if (
            proposed.context != self.context
            or self.current is not None
            and (
                proposed.document()["version"] < self.current.document()["version"]
                or proposed.revision < self.current.revision
                or proposed.revision == self.current.revision
                and proposed != self.current
            )
            or not self._current()
        ):
            raise SharedSettingsError("stale_shared_settings")
        self.current, self.offline = proposed, False

    def validate_update(self, proposed, available, zones):
        if self.offline or not self._current() or self.current is None:
            self.disconnect()
            raise SharedSettingsError("shared_settings_offline")
        self.current.validate_update(proposed, available, zones)
        if not self._current():
            self.disconnect()
            raise SharedSettingsError("shared_settings_offline")

    def resolve_preferred(self, available):
        preferred = None if self.current is None else self.current.document()["preferred"]
        return preferred if preferred in available else None


class DomainTests(unittest.TestCase):
    def test_receiving_client_cache_is_not_an_assistant_domain_owner(self):
        self.assertFalse(hasattr(shared_settings, "SharedSettingsCache"))

    def test_profile_cache_refuses_fork_and_later_version_one_downgrade(self):
        before = profile_state()
        cache = SharedSettingsCache(before.context, lambda: True)
        cache.refresh(before.export())
        degree = next_state(before).document()
        degree["boards"][0]["special_bit"] = "Degree"
        after = SharedSettings(json.dumps(degree).encode())
        cache.refresh(after.export())
        with self.assertRaises(SharedSettingsError):
            cache.refresh(next_state(initial(), revision="3").export())
        self.assertEqual(cache.current, after)
        self.assertTrue(cache.offline)
        cache.refresh(after.export())
        fork = after.document()
        fork["boards"][0]["special_bit"] = "Heart"
        with self.assertRaises(SharedSettingsError):
            cache.refresh(json.dumps(fork).encode())
        self.assertEqual(cache.current, after)

    def test_immutable_copies_and_complete_update(self):
        before = initial()
        detached = before.document()
        detached["quiet_hours"]["days"].clear()
        self.assertEqual(len(before.document()["quiet_hours"]["days"]), 7)
        self.assertNotIn(BOARD, repr(before))
        after = next_state(before)
        before.validate_update(after, BOARDS, ZONES)
        self.assertEqual(SharedSettings(after.export()), after)

    def test_unavailable_reference_is_retained_without_substitution(self):
        before = initial()
        after = next_state(before)
        before.validate_update(after, frozenset(), ZONES)
        changed = after.document()
        changed["appearances"][0]["appearance"] = "White"
        with self.assertRaises(SharedSettingsError):
            before.validate_update(SharedSettings(json.dumps(changed).encode()), frozenset(), ZONES)
        before.validate_update(
            next_state(before, appearances=[], preferred=None), frozenset(), ZONES
        )

    def test_context_unknown_zone_stale_and_noop_are_rejected(self):
        before = initial()
        for changes in (
            {"revision": "3"},
            {"history": str(uuid4())},
            {"revision": "9223372036854775807"},
        ):
            with self.subTest(changes=changes), self.assertRaises(SharedSettingsError):
                before.validate_update(next_state(before, **changes), BOARDS, ZONES)
        with self.assertRaises(SharedSettingsError):
            before.validate_update(next_state(before), BOARDS, frozenset())
        value = before.document() | {"revision": "2"}
        with self.assertRaises(SharedSettingsError):
            before.validate_update(SharedSettings(json.dumps(value).encode()), BOARDS, ZONES)

    def test_cache_disconnect_fork_and_regression_preserve_last_complete_state(self):
        before, alive = initial(), True
        cache = SharedSettingsCache(CONTEXT, lambda: alive)
        cache.refresh(before.export())
        self.assertIsNone(cache.resolve_preferred(frozenset()))
        self.assertEqual(cache.resolve_preferred(BOARDS), BOARD)
        after = next_state(before)
        cache.validate_update(after, BOARDS, ZONES)
        cache.disconnect()
        with self.assertRaises(SharedSettingsError):
            cache.validate_update(after, BOARDS, ZONES)
        alive = False
        with self.assertRaises(SharedSettingsError):
            cache.refresh(before.export())
        alive = True
        cache.refresh(after.export())
        for raw in (
            before.export(),
            b"{}",
            next_state(before, preferred=None).export(),
            next_state(after, collection=str(uuid4())).export(),
        ):
            with self.subTest(raw=raw[:4]), self.assertRaises(SharedSettingsError):
                cache.refresh(raw)
            self.assertEqual(cache.current, after)
            self.assertTrue(cache.offline)

    def test_detected_connection_loss_requires_refresh_even_after_connection_returns(self):
        alive = True
        cache = SharedSettingsCache(CONTEXT, lambda: alive)
        cache.refresh(initial().export())
        alive = False
        with self.assertRaises(SharedSettingsError):
            cache.validate_update(next_state(initial()), BOARDS, ZONES)
        alive = True
        with self.assertRaises(SharedSettingsError):
            cache.validate_update(next_state(initial()), BOARDS, ZONES)
        cache.refresh(initial().export())
        cache.validate_update(next_state(initial()), BOARDS, ZONES)

    def test_throwing_or_nonboolean_host_predicate_withdraws_admission(self):
        failure = False

        def current():
            if failure:
                raise ValueError("synthetic-private")
            return True

        cache = SharedSettingsCache(CONTEXT, current)
        cache.refresh(initial().export())
        failure = True
        with self.assertRaises(SharedSettingsError) as raised:
            cache.validate_update(next_state(initial()), BOARDS, ZONES)
        self.assertNotIn("synthetic-private", str(raised.exception))
        self.assertTrue(cache.offline)
        failure = False
        with self.assertRaises(SharedSettingsError):
            cache.validate_update(next_state(initial()), BOARDS, ZONES)
        invalid = SharedSettingsCache(CONTEXT, lambda: 1)
        with self.assertRaises(SharedSettingsError):
            invalid.refresh(initial().export())


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = SharedSettingsStore(self.root / "authority", CONTEXT)
        self.before = initial()
        self.store.initialize(self.before, BOARDS, ZONES)

    def update(self, before=None, operation=None, permit=None):
        before = before or self.before
        return self.store.update(
            operation or str(uuid4()),
            "admin-a",
            before,
            next_state(before),
            BOARDS,
            ZONES,
            permit or Permit(),
        )

    def test_atomic_original_replay_and_lookup_survive_restart_and_later_edits(self):
        operation = str(uuid4())
        after = self.update(operation=operation)
        latest = self.update(after)
        self.assertEqual(self.store.read(), latest)
        self.store = SharedSettingsStore(self.store.directory, CONTEXT)
        retired = Permit()
        retired.retire()
        self.assertEqual(self.update(operation=operation, permit=retired), after)
        self.assertFalse(retired.claimed)
        self.assertEqual(self.store.lookup(operation, "admin-a"), after)
        self.assertIsNone(self.store.lookup(str(uuid4()), "admin-a"))
        with self.assertRaisesRegex(SharedSettingsError, "operation_mismatch"):
            self.store.lookup(operation, "admin-b")
        with self.assertRaisesRegex(SharedSettingsError, "operation_mismatch"):
            self.update(after, operation)
        self.assertEqual(self.store.read(), latest)

    def test_stale_and_revoked_updates_leave_no_receipt_or_partial_changes(self):
        permit = Permit()
        permit.retire()
        operation = str(uuid4())
        with self.assertRaisesRegex(SharedSettingsError, "unauthorized"):
            self.update(operation=operation, permit=permit)
        self.assertEqual(self.store.read(), self.before)
        self.assertIsNone(self.store.lookup(operation, "admin-a"))
        after = self.update()
        with self.assertRaisesRegex(SharedSettingsError, "stale_shared_settings"):
            self.update()
        self.assertEqual(self.store.read(), after)

    def test_unknown_references_and_zones_never_commit(self):
        value = next_state(self.before).document()
        value["appearances"][0]["appearance"] = "White"
        for available, zones, proposed in (
            (frozenset(), ZONES, SharedSettings(json.dumps(value).encode())),
            (BOARDS, frozenset(), next_state(self.before)),
        ):
            with self.assertRaises(SharedSettingsError):
                self.store.update(
                    str(uuid4()), "admin-a", self.before, proposed, available, zones, Permit()
                )
        self.assertEqual(self.store.read(), self.before)

    def test_backup_and_fresh_restore_preserve_originals_without_overwrite(self):
        operation = str(uuid4())
        after = self.update(operation=operation)
        backup = self.store.backup(self.root / "backup")
        restored = backup.restore(self.root / "restore")
        self.assertEqual(restored.read(), after)
        self.assertEqual(restored.lookup(operation, "admin-a"), after)
        with self.assertRaises(SharedSettingsError):
            backup.restore(self.store.directory)
        self.assertEqual(self.store.read(), after)
        self.assertEqual(self.store.lookup(operation, "admin-a"), after)

    def test_explicit_profile_upgrade_rotation_originals_and_restore(self):
        upgrade = profile_state(next_state(self.before))
        operation = str(uuid4())
        self.store.update(operation, "admin-a", self.before, upgrade, BOARDS, ZONES, Permit())
        changed = next_state(upgrade).document()
        changed["boards"][0]["special_bit"] = "Degree"
        degree = SharedSettings(json.dumps(changed).encode())
        rejected = str(uuid4())
        with self.assertRaises(SharedSettingsError):
            self.store.update(rejected, "admin-a", upgrade, degree, frozenset(), ZONES, Permit())
        self.assertIsNone(self.store.lookup(rejected, "admin-a"))
        self.store.update(str(uuid4()), "admin-a", upgrade, degree, BOARDS, ZONES, Permit())
        restored = self.store.backup(self.root / "profiles-backup").restore(
            self.root / "profiles-restored"
        )
        self.assertEqual(restored.snapshot(), self.store.snapshot())
        self.assertEqual(restored.read(), degree)
        self.assertEqual(restored.lookup(operation, "admin-a"), upgrade)
        self.assertEqual(
            restored.update(operation, "admin-a", self.before, upgrade, BOARDS, ZONES, Permit()),
            upgrade,
        )
        self.assertEqual(restored.read(), degree)
        with self.assertRaises(SharedSettingsError):
            restored.update(
                str(uuid4()),
                "admin-a",
                degree,
                next_state(initial(), revision="4"),
                BOARDS,
                ZONES,
                Permit(),
            )
        self.assertEqual(restored.read(), degree)

    def test_missing_partial_wrong_schema_and_foreign_context_are_not_first_use(self):
        absent = SharedSettingsStore(self.root / "absent", CONTEXT)
        with self.assertRaises(SharedSettingsError):
            absent.read()
        self.assertFalse(absent.directory.exists())
        absent.directory.mkdir()
        with self.assertRaises(SharedSettingsError):
            absent.initialize(self.before, BOARDS, ZONES)
        foreign = SharedSettingsStore(self.store.directory, (str(uuid4()), *CONTEXT[1:]))
        with self.assertRaisesRegex(SharedSettingsError, "context_changed"):
            foreign.read()
        with closing(sqlite3.connect(self.store.path)) as connection:
            connection.execute("PRAGMA user_version=2")
        with self.assertRaises(SharedSettingsError):
            self.store.read()
        with self.assertRaises(SharedSettingsError):
            self.store.backup(self.root / "not-created")
        self.assertFalse((self.root / "not-created").exists())

    def test_missing_marker_corrupt_receipts_and_sidecars_fail_closed(self):
        operation = str(uuid4())
        self.update(operation=operation)
        with closing(sqlite3.connect(self.store.path)) as connection:
            connection.execute("UPDATE receipts SET actor='not an actor'")
            connection.commit()
        with self.assertRaises(SharedSettingsError):
            self.store.read()
        (self.store.directory / MARKER).unlink()
        with self.assertRaises(SharedSettingsError):
            self.store.read()
        self.assertTrue(self.store.path.exists())

    def test_completion_write_fault_keeps_partial_directory_unavailable(self):
        target = SharedSettingsStore(self.root / "interrupted", CONTEXT)
        with patch.object(target, "_marker", side_effect=OSError("synthetic")):
            with self.assertRaises(SharedSettingsError):
                target.initialize(self.before, BOARDS, ZONES)
        self.assertTrue((target.directory / FILENAME).exists())
        with self.assertRaises(SharedSettingsError):
            target.read()
        with self.assertRaises(SharedSettingsError):
            target.initialize(self.before, BOARDS, ZONES)

    def test_actual_exit_before_commit_rolls_back_without_creating_original(self):
        self._crash("before-commit", False)

    def test_actual_exit_after_commit_preserves_exact_original_without_resend(self):
        self._crash("after-commit", True)

    def _crash(self, stage, committed):
        operation = str(uuid4())
        (self.root / ".shared-settings-test").write_bytes(b"1\n")
        completed = subprocess.run(
            [
                sys.executable,
                "-B",
                "-W",
                "error",
                str(Path(__file__).with_name("shared_settings_child.py")),
                str(self.root),
                operation,
                stage,
            ],
            capture_output=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(completed.returncode, 73)
        self.assertEqual(completed.stdout, b"")
        self.assertEqual(completed.stderr, b"")
        expected = next_state(self.before) if committed else self.before
        self.assertEqual(self.store.read(), expected)
        self.assertEqual(self.store.lookup(operation, "admin-a"), expected if committed else None)
        if committed:
            self.assertEqual(self.update(operation=operation), expected)

    def test_receipt_limit_refuses_new_writes_but_preserves_original_lookup(self):
        state = self.before
        first = str(uuid4())
        for index in range(256):
            state = self.update(state, first if index == 0 else str(uuid4()))
        with self.assertRaisesRegex(SharedSettingsError, "receipt_limit"):
            self.update(state)
        self.assertEqual(self.store.read(), state)
        self.assertEqual(self.store.lookup(first, "admin-a"), next_state(self.before))


class HeldSettingsWorker:
    """Synthetic store with one controlled worker boundary for competing callers."""

    def __init__(self):
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.calls = []
        self.state = initial()

    async def execute(self, call):
        self.entered.set()
        await self.release.wait()
        return call()

    def read(self):
        self.calls.append("read")
        return self.state

    def update(self, *_args):
        self.calls.append("write")

    def write(self, owner):
        return owner.update(
            str(uuid4()),
            "admin-a",
            self.state,
            next_state(self.state),
            BOARDS,
            ZONES,
            Permit(),
            lambda: None,
        )


class HostTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_overlapping_policy_reads_share_only_inflight_immutable_settings(self):
        worker = HeldSettingsWorker()
        owner = SharedSettingsHost(worker, worker.execute)
        first = asyncio.create_task(owner.read(lambda: None))
        await worker.entered.wait()
        second = asyncio.create_task(owner.read(lambda: None))
        await asyncio.sleep(0)
        worker.release.set()
        left, right = await asyncio.gather(first, second)
        self.assertEqual(worker.calls, ["read"])
        self.assertEqual(left, right)
        left.document()["quiet_hours"]["enabled"] = True
        self.assertFalse(right.document()["quiet_hours"]["enabled"])
        worker.state = next_state(worker.state)
        self.assertEqual(await owner.read(lambda: None), worker.state)
        self.assertEqual(worker.calls, ["read", "read"])
        await owner.stop()

    async def test_starter_revocation_before_worker_does_not_deny_an_authorized_peer(self):
        worker = HeldSettingsWorker()
        worker.release.set()
        owner = SharedSettingsHost(worker, worker.execute)
        revoked = asyncio.Event()

        def admit_starter():
            if revoked.is_set():
                raise SharedSettingsError("unauthorized")

        # The peer joins and the starter loses access before the queued worker runs.
        first = asyncio.create_task(owner.read(admit_starter))
        peer = asyncio.create_task(owner.read(lambda: None))
        asyncio.get_running_loop().call_soon(revoked.set)
        with self.assertRaisesRegex(SharedSettingsError, "unauthorized"):
            await first
        self.assertEqual(await peer, worker.state)
        self.assertEqual(worker.calls, ["read"])
        await owner.stop()

    async def test_policy_reader_cancellation_and_revocation_are_per_caller(self):
        for cancelled in (0, 1):
            with self.subTest(cancelled=cancelled):
                await self.check_independent_readers(cancelled)

    async def check_independent_readers(self, cancelled):
        worker = HeldSettingsWorker()
        owner = SharedSettingsHost(worker, worker.execute)
        authorized = [True] * 3

        def admit(index):
            if not authorized[index]:
                raise SharedSettingsError("unauthorized")

        tasks = [asyncio.create_task(owner.read(lambda: admit(0)))]
        await worker.entered.wait()
        for index in (1, 2):
            tasks.append(asyncio.create_task(owner.read(lambda i=index: admit(i))))
        await asyncio.sleep(0)
        revoked = 1 - cancelled
        authorized[revoked] = False
        tasks[cancelled].cancel()
        with self.assertRaises(asyncio.CancelledError):
            await tasks[cancelled]
        with self.assertRaisesRegex(SharedSettingsError, "unauthorized"):
            await owner.read(lambda: admit(revoked))
        worker.release.set()
        with self.assertRaisesRegex(SharedSettingsError, "unauthorized"):
            await tasks[revoked]
        self.assertEqual(await tasks[2], initial())
        self.assertEqual(worker.calls, ["read"])
        await owner.stop()

    async def test_provisioning_reads_and_settings_writes_remain_exclusive(self):
        for host_type in (BoardProvisioningHost, SharedSettingsHost):
            with self.subTest(owner=host_type.__name__):
                worker = HeldSettingsWorker()
                owner = host_type(worker, worker.execute)
                private = host_type is BoardProvisioningHost
                task = asyncio.create_task(
                    owner.read(lambda: None) if private else worker.write(owner)
                )
                await worker.entered.wait()
                try:
                    async with asyncio.timeout(2):
                        with self.assertRaisesRegex(SharedSettingsError, "busy"):
                            await owner.read(lambda: None)
                        with self.assertRaisesRegex(SharedSettingsError, "busy"):
                            await worker.write(owner)
                finally:
                    worker.release.set()
                    await task
                    await owner.stop()
                self.assertEqual(worker.calls, ["read" if private else "write"])

    async def test_backup_pause_drains_retained_worker_and_blocks_admission_until_explicit_resume(
        self,
    ):
        entered, release = asyncio.Event(), asyncio.Event()

        class Store:
            def read(self):
                return initial()

        async def execute(call):
            entered.set()
            await release.wait()
            return call()

        owner = SharedSettingsHost(Store(), execute)
        task = asyncio.create_task(owner.read(lambda: None))
        await entered.wait()
        paused = asyncio.create_task(owner.pause_for_backup())
        await asyncio.sleep(0)
        self.assertFalse(paused.done())
        with self.assertRaises(SharedSettingsError):
            await owner.read(lambda: None)
        release.set()
        await paused
        with self.assertRaises(SharedSettingsError):
            await task
        with self.assertRaises(SharedSettingsError):
            await owner.read(lambda: None)
        owner.resume_after_backup()
        self.assertEqual(await owner.read(lambda: None), initial())
        await owner.stop()
        with self.assertRaises(SharedSettingsError):
            owner.resume_after_backup()

    async def test_cancelled_write_remains_owned_and_stop_retires_before_claim(self):
        entered, release = asyncio.Event(), asyncio.Event()
        calls = []
        permit = Permit()

        class Store:
            def read(self):
                return initial()

            def update(self, *_args):
                permit.claim()
                calls.append(True)

        async def execute(call):
            entered.set()
            await release.wait()
            return call()

        owner = SharedSettingsHost(Store(), execute)
        task = asyncio.create_task(
            owner.update(
                str(uuid4()),
                "admin-a",
                initial(),
                next_state(initial()),
                BOARDS,
                ZONES,
                permit,
                lambda: None,
            )
        )
        await entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        with self.assertRaisesRegex(SharedSettingsError, "busy"):
            await owner.read(lambda: None)
        stop = asyncio.create_task(owner.stop())
        await asyncio.sleep(0)
        self.assertFalse(stop.done())
        release.set()
        await stop
        self.assertFalse(calls)
        self.assertFalse(permit.valid)

    async def test_lost_result_after_claim_requires_original_lookup_not_second_write(self):
        claimed, release = asyncio.Event(), asyncio.Event()
        state = initial()
        calls = []
        permit = Permit()

        class Store:
            def update(self, *_args):
                nonlocal state
                permit.claim()
                state = next_state(state)
                calls.append(True)
                return state

        async def execute(call):
            result = call()
            claimed.set()
            await release.wait()
            return result

        owner = SharedSettingsHost(Store(), execute)
        task = asyncio.create_task(
            owner.update(
                str(uuid4()),
                "admin-a",
                initial(),
                next_state(initial()),
                BOARDS,
                ZONES,
                permit,
                lambda: None,
            )
        )
        await claimed.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        stop = asyncio.create_task(owner.stop())
        await asyncio.sleep(0)
        self.assertFalse(stop.done())
        release.set()
        await stop
        self.assertEqual(state.revision, 2)
        self.assertEqual(calls, [True])

    async def test_post_worker_revocation_suppresses_result_and_unknown_failures_are_fixed(self):
        authorized = True

        def admission():
            if not authorized:
                raise SharedSettingsError("unauthorized")

        class Store:
            def read(self):
                return initial()

        async def execute(call):
            nonlocal authorized
            result = call()
            authorized = False
            return result

        owner = SharedSettingsHost(Store(), execute)
        with self.assertRaisesRegex(SharedSettingsError, "unauthorized"):
            await owner.read(admission)
        await owner.stop()


class RealWorkerTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.pool = ThreadPoolExecutor(max_workers=1)

        async def execute(call):
            future = self.pool.submit(call)
            async with asyncio.timeout(5):
                while not future.done():
                    await asyncio.sleep(0.001)
            return future.result()

        self.execute = execute
        self.store = SharedSettingsStore(self.root / "authority", CONTEXT)
        await execute(lambda: self.store.initialize(initial(), BOARDS, ZONES))
        self.host = SharedSettingsHost(self.store, execute)

    async def asyncTearDown(self):
        await self.host.stop()
        self.pool.shutdown(wait=True)
        self.temporary.cleanup()

    async def test_real_commit_fence_worker_original_and_backup_form_one_use_case(self):
        before = await self.host.read(lambda: None)
        checks = []
        fence = CommitFence(lambda: checks.append(True))
        operation = str(uuid4())
        after = await self.host.update(
            operation, "admin-a", before, next_state(before), BOARDS, ZONES, fence, lambda: None
        )
        self.assertEqual(checks, [True])
        self.assertEqual(await self.host.lookup(operation, "admin-a", lambda: None), after)
        backup = await self.host.backup(self.root / "backup", lambda: None)
        restored = await self.execute(lambda: backup.restore(self.root / "restored"))
        self.assertEqual(await self.execute(lambda: restored.lookup(operation, "admin-a")), after)
        self.assertEqual(await self.execute(restored.read), after)

    async def test_real_revoked_fence_rolls_back_all_settings_and_original_rows(self):
        before = initial()
        fence = CommitFence(lambda: None)
        fence.retire()
        operation = str(uuid4())
        with self.assertRaises(SharedSettingsError):
            await self.host.update(
                operation, "admin-a", before, next_state(before), BOARDS, ZONES, fence, lambda: None
            )
        self.assertEqual(await self.host.read(lambda: None), before)
        self.assertIsNone(await self.host.lookup(operation, "admin-a", lambda: None))
