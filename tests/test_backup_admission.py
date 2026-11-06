"""Native pre/post hooks under load and failed preparation, using disposable stores."""

import asyncio
from functools import partial
from threading import Event
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from custom_components.vestahome import backup
from custom_components.vestahome.computer_host import KEY, Computers
from custom_components.vestahome.domain.library import LibraryError
from tests import test_connected_library_host as host_fixture
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class BackupAdmissionTests(ConnectedLibraryFixture, IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = host_fixture.ConnectedLibraryHostTests.asyncSetUp
    worker = host_fixture.ConnectedLibraryHostTests.worker
    send = host_fixture.ConnectedLibraryHostTests.send
    seed_settings = host_fixture.ConnectedLibraryHostTests.seed_settings

    async def test_existing_restore_hold_is_preserved_after_backup(self):
        await self.worker(
            partial(self.roles.change, 1, lambda value: value.update(restore_pending=True), live)
        )
        hass = self.hass()
        await backup.async_pre_backup(hass)
        await backup.async_post_backup(hass)
        self.assertTrue((await self.worker(self.roles.read))["restore_pending"])
        self.assertFalse(self.library.service.backup_paused)
        with self.assertRaises(LibraryError):
            await self.send("alice", "policy")

    def hass(self):
        return SimpleNamespace(data={"vestahome_library": self.library}, is_stopping=False)

    async def held_writer(self):
        entered, release = Event(), Event()

        def work():
            entered.set()
            if not release.wait(5):
                raise AssertionError("Backup admission barrier not released.")

        task = asyncio.create_task(self.library.service._call(work))
        async with asyncio.timeout(2):
            while not entered.is_set():
                await asyncio.sleep(0.001)
        return task, release

    async def assert_live(self):
        self.assertFalse(self.library.service.backup_paused)
        self.assertFalse(self.library.board_configuration.backup_held)
        self.assertIsNone(self.library.connected_library.backup_snapshot)
        self.assertFalse((await self.worker(self.roles.read))["restore_pending"])
        self.assertEqual((await self.send("alice", "policy"))["role"], "User")

    async def test_full_ordinary_queue_reserves_backup_admission_and_restores_live_access(self):
        hass, service = self.hass(), self.library.service
        computers = Computers(hass, self.library)
        hass.data[KEY] = computers
        await computers.load()
        writer, release = await self.held_writer()
        queued = [asyncio.create_task(service._read(lambda: None)) for _ in range(31)]
        preparation = None
        try:
            await asyncio.sleep(0)
            self.assertTrue(service._work.full)
            preparation = asyncio.create_task(backup.async_pre_backup(hass))
            async with asyncio.timeout(2):
                while len(service._work.pending) < 32 and not preparation.done():
                    await asyncio.sleep(0)
            self.assertFalse(preparation.done())
            self.assertEqual(len(service._work.pending), 32)
            release.set()
            await writer
            await asyncio.gather(*queued)
            await preparation
            self.assertTrue(service.backup_paused)
            self.assertTrue((await self.worker(self.roles.read))["restore_pending"])
            await backup.async_post_backup(hass)
            await self.assert_live()
        finally:
            release.set()
            await asyncio.gather(
                writer, *queued, *([preparation] if preparation else []), return_exceptions=True
            )

    async def test_failed_later_participant_unwinds_only_live_holds_and_next_backup_succeeds(self):
        _before, settings = await self.seed_settings()
        hass = self.hass()
        computers = Computers(hass, self.library)
        hass.data[KEY] = computers
        await computers.load()
        pause, attempts = settings.pause_for_backup, 0

        async def failing_pause():
            nonlocal attempts
            attempts += 1
            await pause()
            if attempts == 1:
                raise LibraryError("library_busy")

        with patch.object(settings, "pause_for_backup", failing_pause):
            with self.assertRaisesRegex(LibraryError, "library_busy"):
                await backup.async_pre_backup(hass)
            self.assertFalse(settings.paused)
            self.assertIsNone(computers.backup_snapshot)
            await self.assert_live()
            await backup.async_pre_backup(hass)
            await backup.async_post_backup(hass)
        await self.assert_live()

    async def test_cancelled_preparation_drains_actual_work_then_clears_its_live_hold(self):
        hass = self.hass()
        writer, release = await self.held_writer()
        preparation = asyncio.create_task(backup.async_pre_backup(hass))
        try:
            await asyncio.sleep(0)
            preparation.cancel()
            await asyncio.sleep(0)
            self.assertFalse(preparation.done())
            self.assertFalse(self.library.service._worker.cancelled())
        finally:
            release.set()
            await writer
            with self.assertRaises(asyncio.CancelledError):
                await preparation
        await self.assert_live()
