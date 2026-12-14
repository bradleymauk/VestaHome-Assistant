"""Retained-worker backup cancellation and archive startup admission."""

import asyncio
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_content_backup import current_installation

from custom_components.vestahome import content_backup as backup
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_service import LibraryService
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.template_store import TemplateStore
from tests import owned_merge_backup_fixture as merge
from tests.queued_work import assert_queued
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
        self.repository = current_installation(self.directory)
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
        def seed():
            owner = self.repository.repository
            merge.enroll(owner)
            value = merge.proposal(owner.validate_startup().collection_id)
            return value, merge.exchange(owner, value)

        value, expected = await self.worker(seed)
        entered, release = threading.Event(), threading.Event()

        def held(_directory, name):
            self.assertNotEqual(threading.get_ident(), self.main_thread)
            if name == backup.DATABASES[0]:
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
                await assert_queued(self, self.service.async_get_playground())
                with self.assertRaisesRegex(LibraryStorageError, "library_shutdown_incomplete"):
                    await self.service.async_close(timeout=0.01)
                self.assertIsNotNone(self.service._worker)
            finally:
                release.set()
                await self.service.async_close(timeout=5)
        self.assertEqual(self.service.state, "closed")

        def check_archive():
            destination = self.root / "backup"
            backup.validate_backup(destination)
            archived = current_installation(destination)
            archived.validate_existing()
            return merge.exchange(archived.repository, merge.original_request(value))

        self.assertEqual(await self.worker(check_archive), expected)

    async def test_sealed_export_cannot_start_as_an_active_library(self):
        archive = self.root / "backup"
        await self.service.async_backup_content(str(archive))
        candidate = LibraryService(current_installation(archive), self.worker)
        self.addAsyncCleanup(candidate.async_close)
        with self.assertRaisesRegex(LibraryStorageError, "content_archive_read_only"):
            await candidate.async_start()
        self.assertEqual(candidate.state, "failed")
        self.assertIsNotNone(await self.worker(lambda: backup.validate_backup(archive)))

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
