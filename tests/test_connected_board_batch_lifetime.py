"""Real retained scheduler fences while a synthetic detail encoder is held."""

import asyncio
import unittest
from functools import partial
from threading import Event
from unittest.mock import patch

from custom_components.vestahome import connected_board_detail_page as pages
from custom_components.vestahome.domain.library import LibraryError
from tests import test_connected_board_batches as batches
from tests import test_connected_library_host as hosts
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class BoardDetailLifetimeTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    asyncSetUp = hosts.ConnectedLibraryHostTests.asyncSetUp
    worker = hosts.ConnectedLibraryHostTests.worker
    send = hosts.ConnectedLibraryHostTests.send

    async def wait_for_encoder(self, entered):
        async with asyncio.timeout(5):
            while not entered.is_set():
                await asyncio.sleep(0.001)

    async def test_cancelled_detail_read_drains_before_next_admitted_read(self):
        identities = await self.worker(
            partial(batches.ConnectedBoardBatchTests.seed_details, self, worst=True)
        )
        policy = await self.send("alice", "policy")
        entered, release = Event(), Event()
        select = pages._select_page

        def held(*args):
            entered.set()
            if not release.wait(5):
                raise OSError("Synthetic encoder barrier expired.")
            return select(*args)

        with patch.object(pages, "_select_page", held):
            read = asyncio.create_task(
                self.send(
                    "alice", "get_boards", identities=identities, generation=policy["generation"]
                )
            )
            queued = None
            try:
                await self.wait_for_encoder(entered)
                read.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await read
                self.assertIsNotNone(self.library.service._worker)
                queued = asyncio.create_task(self.send("alice", "policy"))
                await asyncio.sleep(0)
                self.assertFalse(queued.done())
            finally:
                release.set()
            self.assertIsNotNone(queued)
            result = await asyncio.wait_for(queued, 5)
        self.assertEqual(result["generation"], policy["generation"])
        self.assertEqual(self.library.service.state, "ready")
        self.assertFalse(self.library.service._gateway_fences)

    async def test_shutdown_waits_for_detail_encoder_and_suppresses_its_reply(self):
        identities = await self.worker(
            partial(batches.ConnectedBoardBatchTests.seed_details, self, worst=True)
        )
        policy = await self.send("alice", "policy")
        entered, release = Event(), Event()
        select = pages._select_page

        def held(*args):
            entered.set()
            if not release.wait(5):
                raise OSError("Synthetic encoder barrier expired.")
            return select(*args)

        with patch.object(pages, "_select_page", held):
            read = asyncio.create_task(
                self.send(
                    "alice", "get_boards", identities=identities, generation=policy["generation"]
                )
            )
            stop = None
            try:
                await self.wait_for_encoder(entered)
                stop = asyncio.create_task(self.library.async_stop(None))
                await asyncio.sleep(0)
                self.assertFalse(stop.done(), "Shutdown must retain the actual encoding worker.")
            finally:
                release.set()
            self.assertIsNotNone(stop)
            await asyncio.wait_for(stop, 5)
            with self.assertRaises((LibraryError, asyncio.CancelledError)):
                await asyncio.wait_for(read, 5)
        self.assertIsNone(self.library.service._worker)
        self.assertFalse(self.library.service._gateway_fences)
