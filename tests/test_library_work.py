"""Four-client scheduling over real disposable SQLite connections, no HA/devices."""

import asyncio
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from custom_components.vestahome.library_database import LibraryStorageError
from tests import test_library_service as fixture
from tests.test_animation_player import SocketFreeTestLoop


class LibraryWorkTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop
    run_worker = fixture.LibraryServiceTests.run_worker
    wait_thread = fixture.LibraryServiceTests.wait_thread

    async def asyncSetUp(self):
        await fixture.LibraryServiceTests.asyncSetUp(self)
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.addCleanup(self.pool.shutdown, wait=True)
        await self.service.async_start()

    def reader(self, entered, release):
        with closing(self.store.database._connect(readonly=True)) as connection:
            connection.execute("BEGIN")
            value = connection.execute("SELECT generation FROM collection").fetchone()[0]
            entered.set()
            if not release.wait(5):
                raise AssertionError("Read barrier not released.")
            self.assertEqual(
                connection.execute("SELECT generation FROM collection").fetchone()[0], value
            )
            connection.execute("COMMIT")
            return value

    async def test_four_clients_read_together_and_a_writer_fences_later_readers(self):
        release = threading.Event()
        entered = [threading.Event() for _ in range(4)]
        tasks = [
            asyncio.create_task(self.service._read(lambda start=start: self.reader(start, release)))
            for start in entered
        ]
        write_entered, write_release, last_entered = (
            threading.Event(),
            threading.Event(),
            threading.Event(),
        )

        def write():
            with closing(self.store.database._connect(readonly=False)) as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("UPDATE collection SET generation=generation+1")
                write_entered.set()
                if not write_release.wait(5):
                    raise AssertionError("Write barrier not released.")
                connection.execute("COMMIT")

        writer = last = None
        try:
            for start in entered:
                await self.wait_thread(start)
            self.assertEqual(len(self.service._work.active), 4)
            writer = asyncio.create_task(self.service._call(write))
            last = asyncio.create_task(
                self.service._read(lambda: self.reader(last_entered, write_release))
            )
            await asyncio.sleep(0)
            self.assertFalse(write_entered.is_set())
            self.assertFalse(last_entered.is_set())
            release.set()
            await self.wait_thread(write_entered)
            self.assertFalse(last_entered.is_set(), "Later reads cannot starve an admitted writer.")
            self.assertEqual(await asyncio.gather(*tasks), [0, 0, 0, 0])
            write_release.set()
            await writer
            self.assertEqual(await last, 1)
        finally:
            release.set()
            write_release.set()
            await asyncio.gather(
                *tasks, *[task for task in (writer, last) if task], return_exceptions=True
            )

    async def test_backup_fences_queued_jobs_and_drains_every_active_reader(self):
        await self.check_drain(backup=True)

    async def test_shutdown_fences_queued_jobs_and_drains_every_active_reader(self):
        await self.check_drain(backup=False)

    async def check_drain(self, *, backup):
        release = threading.Event()
        entered = [threading.Event() for _ in range(4)]
        tasks = [
            asyncio.create_task(self.service._read(lambda start=start: self.reader(start, release)))
            for start in entered
        ]
        queued = drain = None
        calls = []
        try:
            for start in entered:
                await self.wait_thread(start)
            queued = asyncio.create_task(self.service._call(lambda: calls.append("late")))
            await asyncio.sleep(0)
            drain = asyncio.create_task(
                self.service.async_pause_for_backup() if backup else self.service.async_close()
            )
            await asyncio.sleep(0)
            self.assertFalse(drain.done())
            self.assertEqual(calls, [])
            release.set()
            self.assertEqual(await asyncio.gather(*tasks), [0, 0, 0, 0])
            await drain
            with self.assertRaisesRegex(
                LibraryStorageError, "library_busy" if backup else "library_closed"
            ):
                await queued
            self.assertEqual(calls, [])
            self.assertEqual(self.service.state, "ready" if backup else "closed")
        finally:
            release.set()
            await asyncio.gather(
                *tasks, *[task for task in (queued, drain) if task], return_exceptions=True
            )
            self.service.backup_paused = False
