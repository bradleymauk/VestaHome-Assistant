"""One retained worker for starter metadata, without sockets, HA or real data."""

import asyncio
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from custom_components.vestahome.connected_mixed_recovery import templates_request
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests.queued_work import assert_queued
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class TemplateServiceTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        directory = TemporaryDirectory(prefix="vestahome-template-worker-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.library = InstallationRepository(self.root / "content" / "library.sqlite3")
        self.host = LibraryHost(self.library, self.worker)
        self.service = self.host.service
        self.addAsyncCleanup(self.host.async_stop, None)
        await self.host.async_start()
        await self.host.async_attach_existing_connected(lambda: None)
        self.sql = self.host.connected_library.repository
        self.hass = SimpleNamespace(data={DATA_KEY: self.host}, is_stopping=False)
        self.lease = SimpleNamespace(active=True)

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def request(self, **request):
        reviewer = SimpleNamespace(
            user_id="ha_admin",
            token_id="ha_browser",
            check_owner=lambda _: None,
            close=lambda: None,
        )
        payload = await templates_request(
            self.hass,
            object(),
            self.host,
            self.lease,
            json.dumps(request),
            bind=AsyncMock(return_value=reviewer),
        )
        return json.loads(payload)

    async def test_browse_does_not_enable_or_change_library_and_malformed_rows_fail_closed(self):
        path = self.library.database._path
        before = path.read_bytes()
        self.assertEqual((await self.request(op="status"))["state"], "uninitialized")
        self.assertEqual(path.read_bytes(), before)
        await self.request(op="initialize")

        def damage():
            from contextlib import closing

            with closing(self.library.database._connect(readonly=False)) as db:
                db.execute("DELETE FROM template_states WHERE id='warm-welcome'")

        await self.worker(damage)
        with self.assertRaisesRegex(LibraryError, "templates_unavailable"):
            await self.request(op="status")
        self.assertEqual(self.service.state, "ready")
        self.assertTrue(self.service.catalog_supported)

    async def test_retired_admin_cannot_enable_template_state(self):
        with patch.object(
            self.sql, "_before_commit", side_effect=lambda _: setattr(self.lease, "active", False)
        ):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.request(op="initialize")
        self.lease.active = True
        self.assertEqual((await self.request(op="status"))["state"], "uninitialized")

    async def test_cancelled_caller_keeps_worker_owned_and_original_receipt_reconcilable(self):
        state = await self.request(op="initialize")
        request = dict(
            op="hide",
            request_id=str(uuid4()),
            store_id=state["store_id"],
            generation="0",
            identities=["warm-welcome"],
        )
        started, release = threading.Event(), threading.Event()

        def hold(_connection):
            started.set()
            if not release.wait(3):
                raise RuntimeError("Synthetic release timeout")

        with patch.object(self.sql, "_before_commit", side_effect=hold):
            operation = asyncio.create_task(self.request(**request))
            try:
                async with asyncio.timeout(2):
                    while not started.is_set():
                        await asyncio.sleep(0.001)
                await assert_queued(self, self.request(op="status"))
                operation.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await operation
            finally:
                release.set()
            async with asyncio.timeout(2):
                while self.service._worker is not None:
                    await asyncio.sleep(0.001)
        self.assertEqual((await self.request(op="status"))["generation"], "0")
        self.assertEqual((await self.request(**request))["generation"], "1")
        self.assertEqual((await self.request(**request))["generation"], "1")
