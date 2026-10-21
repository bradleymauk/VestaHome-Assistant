"""Retained-worker backup cancellation and staged-restore startup admission."""

import asyncio
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_scheduling import NOW, definition, request

from custom_components.vestahome import content_backup as backup
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_service import LibraryService
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.template_store import TemplateStore
from tests.test_animation_player import SocketFreeTestLoop


class ContentBackupServiceTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-content-worker-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.directory = self.root / "data"
        self.repository = InstallationRepository(self.directory / "library.sqlite3")
        self.service = LibraryService(
            self.repository,
            self.worker,
            history=HistoryInstallation(self.directory / "history.sqlite3"),
            templates=TemplateStore(self.directory / "templates.sqlite3"),
            schedules=ScheduleStore(self.directory / "schedules.sqlite3"),
        )
        self.addAsyncCleanup(self.service.async_close)
        await self.service.async_start()

    async def worker(self, call):
        future = self.pool.submit(call)
        async with asyncio.timeout(10):
            while not future.done():
                await asyncio.sleep(0.001)
        return future.result()

    async def test_cancelled_backup_keeps_gate_until_shutdown_drains_verified_bundle(self):
        entered, release = threading.Event(), threading.Event()

        def held(_directory, name):
            self.assertNotEqual(threading.get_ident(), self.main_thread)
            if name == "library.sqlite3":
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("Synthetic backup release timeout.")

        self.main_thread = threading.get_ident()
        with patch.object(backup, "_phase", side_effect=held):
            task = asyncio.create_task(self.service.async_backup_content(str(self.root / "backup")))
            try:
                async with asyncio.timeout(3):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await self.service.async_get_playground()
                with self.assertRaisesRegex(LibraryStorageError, "library_shutdown_incomplete"):
                    await self.service.async_close(timeout=0.01)
                self.assertIsNotNone(self.service._worker)
            finally:
                release.set()
                await self.service.async_close(timeout=5)
        self.assertEqual(self.service.state, "closed")
        await self.worker(lambda: backup.validate_backup(self.root / "backup"))

    async def test_pending_restore_blocks_product_start_until_exact_offline_activation(self):
        await self.service.async_backup_content(str(self.root / "backup"))
        destination = self.root / "restored"
        identity = await self.worker(
            lambda: backup.restore_backup(self.root / "backup", destination)
        )
        restored = LibraryService(
            InstallationRepository(destination / "library.sqlite3"), self.worker
        )
        self.addAsyncCleanup(restored.async_close)
        with self.assertRaisesRegex(LibraryStorageError, "content_restore_pending"):
            await restored.async_start()
        self.assertEqual(restored.state, "failed")
        await self.worker(lambda: backup.activate_restore(destination, identity, confirm=True))
        await restored.async_start()
        self.assertEqual(restored.state, "ready")

    async def test_wrong_owner_paths_and_backup_failures_do_not_disable_library(self):
        self.service._templates = TemplateStore(self.root / "wrong.sqlite3")
        with self.assertRaisesRegex(LibraryError, "invalid_content_backup_owners"):
            await self.service.async_backup_content(str(self.root / "backup"))
        self.assertEqual(self.service.state, "ready")
        self.service._templates = TemplateStore(self.directory / "templates.sqlite3")
        await self.worker(lambda: (self.directory / "templates.sqlite3").write_bytes(b"partial"))
        with self.assertRaisesRegex(LibraryError, "content_backup_unavailable"):
            await self.service.async_backup_content(str(self.root / "backup"))
        self.assertEqual(self.service.state, "ready")
        await self.service.async_get_playground()

    async def test_restored_schedule_runtime_and_manual_publication_never_dispatch_while_held(self):
        store = self.service._schedules
        state = await self.worker(store.initialize)
        change = request(state, id="00000000-0000-0000-0000-000000000333", definition=definition())
        await self.worker(lambda: store.mutate(change, NOW, "UTC"))
        await self.service.async_backup_content(str(self.root / "backup"))
        destination = self.root / "restored"
        identity = await self.worker(
            lambda: backup.restore_backup(self.root / "backup", destination)
        )
        await self.worker(lambda: backup.activate_restore(destination, identity, confirm=True))
        restored = LibraryService(
            InstallationRepository(destination / "library.sqlite3"),
            self.worker,
            schedules=ScheduleStore(destination / "schedules.sqlite3"),
        )
        self.addAsyncCleanup(restored.async_close)
        await restored.async_start()
        resolutions = []
        runtime = ScheduleRuntime(
            restored,
            lambda target: resolutions.append(target),
            lambda: "UTC",
            clock=lambda: NOW.replace(minute=2),
        )
        self.addAsyncCleanup(runtime.close)
        with self.assertRaisesRegex(LibraryError, "restore_review_required"):
            await runtime.tick()
        self.assertTrue(runtime.startup)
        state = await self.worker(restored._schedules.snapshot)
        manual = request(
            state, "publish_now", id=change["id"], revision=1, confirm=True, override_quiet=False
        )
        with self.assertRaisesRegex(LibraryError, "restore_review_required"):
            await runtime.manual(json.dumps(manual))
        self.assertEqual(resolutions, [])
        self.assertEqual(await self.worker(restored._schedules.snapshot), state)
