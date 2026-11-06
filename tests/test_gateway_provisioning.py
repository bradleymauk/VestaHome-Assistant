"""First-use backend with real disposable SQLite and synthetic fresh HA admins."""

import asyncio
import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import gateway_provisioning_store as storage
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.gateway_management_host import STATE_KEY
from custom_components.vestahome.gateway_provisioning_control import COMMAND, async_provision
from custom_components.vestahome.gateway_runtime import RUNTIME_KEY, GatewayRuntime, _existing
from custom_components.vestahome.library_adoption_receipts import FILENAME, AdoptionReceiptStore
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_initialization import InstallationLibrary
from custom_components.vestahome.library_installation import InstallationRepository
from tests import test_gateway_client_host as fixture


class CollectionMetadataTests(unittest.TestCase):
    def test_gateway_collection_read_preserves_each_admitted_storage_family(self):
        for family in ("legacy", "catalog", "connected"):
            with (
                self.subTest(family=family),
                TemporaryDirectory(prefix="vestahome-collection-") as root,
            ):
                path = Path(root) / "data/library.sqlite3"
                if family == "legacy":
                    InstallationLibrary(path).validate_startup()
                owner = InstallationRepository(path, connected_fresh=family == "connected")
                metadata = owner.validate_startup()
                before, version = path.read_bytes(), owner.database.header_version()
                self.assertEqual(storage.library_collection(owner), metadata.collection_id)
                self.assertEqual(owner.database.header_version(), version)
                self.assertEqual(path.read_bytes(), before)


class ProvisioningTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.ClientTransportTests.loop_factory
    make_store = fixture.ClientTransportTests.make_store
    make_host = fixture.ClientTransportTests.make_host
    capture = fixture.ClientTransportTests.capture
    commit = fixture.ClientTransportTests.commit
    bind = fixture.ClientTransportTests.bind

    async def asyncSetUp(self):
        await fixture.ClientTransportTests.asyncSetUp(self)
        self.manager.close()
        self.reviewer.close()
        await self.host.async_stop()
        await self.coordinator.async_stop()
        self.hass.data.pop(STATE_KEY, None)
        self.config_root = self.root / "fresh-ha"
        self.config_root.mkdir()
        self.directory = self.config_root / "vestahome" / "gateway"
        self.checkpoint = self.root / "first-use-checkpoint"
        self.hass.config = SimpleNamespace(
            path=lambda *parts: str(self.config_root.joinpath(*parts))
        )
        self.hass.async_add_executor_job = self.execute
        self.library = LibraryHost(
            InstallationRepository(self.directory.parent / "library.sqlite3"), self.execute
        )
        self.hass.data[DATA_KEY] = self.library
        await self.library.async_start()
        self.assertEqual(self.library.service.state, "ready")
        self.runtime = self.hass.data[RUNTIME_KEY] = GatewayRuntime(self.hass)
        self.settings = {
            "gateway": {
                "enabled": True,
                "origin": self.identity.origin,
                "checkpoint_directory": str(self.checkpoint),
            }
        }
        self.assertFalse(await self.runtime.configure(self.settings))

    async def asyncTearDown(self):
        self.release.set()
        self.worker_release.set()
        await self.runtime.async_stop()
        await self.library.async_stop(None)
        await fixture.ClientTransportTests.asyncTearDown(self)

    async def control(self, action="status", *, connection=None, **fields):
        await async_provision(
            self.hass,
            connection or self.browser,
            {"id": 1, "type": COMMAND, "action": action, **fields},
            bind=self.bind,
        )
        return self.responses[-1]

    async def review(self):
        result = await self.control("review", new_installation=True, independent_checkpoint=True)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[1]["state"], "review")
        return result[1]

    async def confirm(self, review):
        return await self.control(
            "confirm",
            operation=review["operation"],
            confirmation=review["confirmation"],
            confirmed=True,
        )

    def files(self):
        paths = (
            [*self.directory.parent.rglob("*"), *self.checkpoint.rglob("*")]
            if self.checkpoint.exists()
            else list(self.directory.parent.rglob("*"))
        )
        return {str(path): path.read_bytes() for path in paths if path.is_file()}

    async def test_review_is_read_only_and_confirmation_creates_empty_suspended_stores(self):
        before = self.files()
        self.assertEqual((await self.control())[1]["state"], "fresh")
        reviewed = await self.review()
        self.assertEqual(before, self.files())
        result = await self.confirm(reviewed)
        self.assertEqual(result[1], {"state": "complete", "operation": reviewed["operation"]})
        self.assertEqual(self.library.service.state, "ready")
        self.assertNotIn(STATE_KEY, self.hass.data)
        self.assertIsNone(self.library.adoption_receipts)
        self.assertEqual(
            (await self.control(operation=reviewed["operation"]))[1]["state"], "complete"
        )
        stores = await self.execute(lambda: _existing(self.directory, self.runtime.configuration))
        self.assertEqual((await self.execute(stores[1].load)).approvals.rows, ())
        self.assertEqual((await self.execute(stores[1].load)).receipts, ())
        self.assertTrue(await self.runtime.configure(self.settings))
        self.assertIsNone(self.hass.data[STATE_KEY].host.coordinator._active)

    async def test_existing_or_partial_state_is_never_reset(self):
        self.directory.mkdir()
        before = self.files()
        self.assertEqual((await self.control())[1]["state"], "existing")
        self.assertEqual(
            (await self.control("review", new_installation=True, independent_checkpoint=True))[1],
            "unavailable",
        )
        self.assertEqual(before, self.files())

    async def test_confirmation_is_one_use_and_unknown_original_is_not_rollback(self):
        reviewed = await self.review()
        self.assertEqual((await self.confirm(reviewed))[1]["state"], "complete")
        before = self.files()
        self.assertEqual((await self.confirm(reviewed))[1], "unavailable")
        self.assertEqual((await self.control(operation=str(uuid4())))[1]["state"], "unknown")
        self.assertEqual(before, self.files())

    async def test_admin_and_exact_confirmation_fields_are_required(self):
        self.assertEqual(
            (
                await self.control(
                    "review", new_installation=True, independent_checkpoint=True, path="private"
                )
            )[1],
            "invalid_format",
        )
        for fields in (
            {"new_installation": 1, "independent_checkpoint": True},
            {"new_installation": True, "independent_checkpoint": False},
        ):
            self.assertEqual((await self.control("review", **fields))[1], "invalid_format")
        self.assertEqual((await self.control(connection=self.connection))[1], "unavailable")
        self.user.is_admin = False
        self.assertEqual((await self.control())[1], "unavailable")
        self.assertFalse(self.directory.exists())

    async def test_other_browser_cannot_use_or_consume_the_original_review(self):
        reviewed = await self.review()
        other = SimpleNamespace(**vars(self.browser))
        other.subscriptions = {}
        result = await self.control(
            "confirm",
            connection=other,
            operation=reviewed["operation"],
            confirmation=reviewed["confirmation"],
            confirmed=True,
        )
        self.assertEqual(result[1], "unavailable")
        self.assertEqual((await self.confirm(reviewed))[1]["state"], "complete")

    async def test_expired_review_cannot_confirm(self):
        reviewed = await self.review()
        with patch(
            "custom_components.vestahome.gateway_provisioning.monotonic",
            return_value=float("inf"),
        ):
            self.assertEqual((await self.confirm(reviewed))[1], "unavailable")
        self.assertFalse(self.directory.exists())

    async def test_revoked_admin_cannot_use_review(self):
        reviewed = await self.review()
        self.auth.revoke_token(self.browser_token.id)
        self.assertEqual((await self.confirm(reviewed))[1], "unavailable")
        self.assertFalse(self.directory.exists())

    async def test_partial_failures_are_blocked_and_only_complete_sets_can_be_sealed(self):
        reviewed = await self.review()

        def fail(stage):
            if stage == "receipts":
                raise OSError("Synthetic interrupted setup.")

        with patch.object(storage, "_boundary", fail):
            self.assertEqual((await self.confirm(reviewed))[1], "unavailable")
        self.assertEqual(
            (await self.control(operation=reviewed["operation"]))[1]["state"], "incomplete"
        )
        self.assertFalse(await self.runtime.configure(self.settings))
        self.assertEqual(
            (await self.control("reconcile", operation=reviewed["operation"], confirmed=True))[1][
                "state"
            ],
            "complete",
        )
        self.assertTrue(await self.runtime.configure(self.settings))

    async def test_missing_store_reconciliation_never_recreates_it(self):
        reviewed = await self.review()

        def fail(stage):
            if stage == "identity":
                raise OSError("Synthetic interrupted setup.")

        with patch.object(storage, "_boundary", fail):
            self.assertEqual((await self.confirm(reviewed))[1], "unavailable")
        before = self.files()
        self.assertEqual(
            (await self.control("reconcile", operation=reviewed["operation"], confirmed=True))[1],
            "unavailable",
        )
        self.assertEqual(before, self.files())
        self.assertFalse((self.directory / "ledger").exists())

    async def test_cancellation_before_claim_creates_nothing_and_retains_worker(self):
        reviewed = await self.review()
        entered, release = threading.Event(), threading.Event()
        original = CommitFence.claim

        def held(fence):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("Fixture barrier timed out.")
            original(fence)

        with patch.object(CommitFence, "claim", held):
            running = asyncio.create_task(self.confirm(reviewed))
            try:
                async with asyncio.timeout(5):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                running.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await running
                self.assertIsNotNone(self.runtime.provisioning._task)
                self.assertFalse(self.directory.exists())
            finally:
                release.set()
            await self.runtime.provisioning.drain()
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.library.service.state, "ready")

    async def test_lost_reply_after_claim_is_recovered_by_status_without_reexecution(self):
        reviewed = await self.review()
        entered, release = threading.Event(), threading.Event()

        def held(stage):
            if stage == "intent":
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("Fixture barrier timed out.")

        with patch.object(storage, "_boundary", held):
            running = asyncio.create_task(self.confirm(reviewed))
            try:
                async with asyncio.timeout(5):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                running.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await running
            finally:
                release.set()
            await self.runtime.provisioning.drain()
        self.assertEqual(
            (await self.control(operation=reviewed["operation"]))[1]["state"], "complete"
        )
        before = self.files()
        self.assertEqual((await self.confirm(reviewed))[1], "unavailable")
        self.assertEqual(before, self.files())

    async def test_actual_process_exits_preserve_partial_or_complete_originals(self):
        for stage in ("intent", "identity", "ledger", "checkpoint", "receipts", "complete"):
            with self.subTest(stage=stage):
                await self._crash_case(stage)

    async def _crash_case(self, stage):
        base = self.root / f"crash-{stage}"
        self.assertTrue(base.is_relative_to(self.root))
        base.mkdir()
        (base / ".provision-test-root").write_bytes(b"isolated-provisioning-v1\n")
        (base / "ha").mkdir()
        repository = InstallationRepository(base / "ha" / "vestahome" / "library.sqlite3")
        await self.execute(repository.validate_startup)
        collection = await self.execute(
            lambda: repository.repository._transaction(
                lambda catalog: catalog.connection.execute(
                    "SELECT collection_id FROM collection"
                ).fetchone()[0]
            )
        )
        operation = str(uuid4())
        child = await self.execute(
            lambda: subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-W",
                    "error",
                    str(Path(__file__).with_name("gateway_provisioning_child.py")),
                    str(base),
                    stage,
                    operation,
                ],
                capture_output=True,
                timeout=15,
                check=False,
            )
        )
        self.assertEqual(child.returncode, 73)
        self.assertEqual(child.stderr, b"")
        target = storage.ProvisionTarget(
            base / "ha" / "vestahome" / "gateway",
            base / "checkpoint",
            "https://fixture.invalid/",
            collection,
        )
        receipts = AdoptionReceiptStore(repository.database._path.parent / FILENAME)
        result = await self.execute(lambda: storage.inspect(target, receipts, operation))
        self.assertEqual(result["state"], "complete" if stage == "complete" else "incomplete")
        self.assertEqual(result["operation"], operation)
        with self.assertRaises(ApprovalError):
            await self.execute(
                lambda: storage.provision(
                    target, repository, receipts, str(uuid4()), "fixture-admin", None
                )
            )

    async def test_checkpoint_and_receipt_remnants_block_first_use(self):
        self.checkpoint.mkdir()
        self.assertEqual(
            (await self.control("review", new_installation=True, independent_checkpoint=True))[1],
            "unavailable",
        )
        self.checkpoint.rmdir()
        for name in (
            FILENAME,
            "adoption-receipts.registered",
            FILENAME + "-journal",
            FILENAME + "-wal",
            FILENAME + "-shm",
        ):
            with self.subTest(kind=name):
                path = self.directory.parent / name
                path.write_bytes(b"synthetic-existing-state")
                before = self.files()
                self.assertEqual(
                    (
                        await self.control(
                            "review", new_installation=True, independent_checkpoint=True
                        )
                    )[1],
                    "unavailable",
                )
                self.assertFalse(self.directory.exists())
                self.assertEqual(before, self.files())
                path.unlink()

    async def test_malformed_completion_never_becomes_recovery_permission(self):
        reviewed = await self.review()
        await self.confirm(reviewed)
        marker = self.directory / storage.COMPLETE
        value = json.loads(marker.read_bytes())
        value["version"] = True
        marker.write_text(json.dumps(value), encoding="utf-8")
        before = self.files()
        self.assertEqual((await self.control(operation=reviewed["operation"]))[1], "unavailable")
        self.assertEqual(
            (await self.control("reconcile", operation=reviewed["operation"], confirmed=True))[1],
            "unavailable",
        )
        self.assertFalse(await self.runtime.configure(self.settings))
        self.assertEqual(before, self.files())

    async def test_stop_drains_claimed_provisioning_before_releasing_runtime(self):
        await self._drain_claimed("stop")

    async def test_reconfiguration_drains_claimed_provisioning_before_opening_paths(self):
        await self._drain_claimed("configure")

    async def _drain_claimed(self, action):
        reviewed = await self.review()
        entered, release = threading.Event(), threading.Event()

        def held(stage):
            if stage == "intent":
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("Fixture barrier timed out.")

        with patch.object(storage, "_boundary", held):
            running = asyncio.create_task(self.confirm(reviewed))
            closing = None
            try:
                async with asyncio.timeout(5):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                closing = asyncio.create_task(
                    self.runtime.async_stop()
                    if action == "stop"
                    else self.runtime.configure({"gateway": {"enabled": False}})
                )
                await asyncio.sleep(0)
                self.assertFalse(closing.done())
                self.assertIsNotNone(self.runtime.provisioning._task)
                self.assertNotIn(STATE_KEY, self.hass.data)
            finally:
                release.set()
            await closing
            self.assertEqual((await running)[1], "unavailable")
        if action == "stop":
            self.runtime = self.hass.data[RUNTIME_KEY] = GatewayRuntime(self.hass)
        self.assertTrue(await self.runtime.configure(self.settings))
        self.assertEqual(
            (await self.control(operation=reviewed["operation"]))[1]["state"], "complete"
        )
        self.assertIsNone(self.hass.data[STATE_KEY].host.coordinator._active)
