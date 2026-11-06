"""Native computer reads borrow the connected gate; no HA, files or credentials."""

import asyncio
import unittest
from types import SimpleNamespace as NS

from custom_components.vestahome.computer_host import Computers
from custom_components.vestahome.connected_role_store import initial
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class ComputerReadAdmissionTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_native_role_reads_share_the_existing_connected_worker_gate(self):
        gate = asyncio.Lock()
        active = maximum = admissions = 0

        async def worker(call):
            nonlocal active, maximum
            active += 1
            maximum = max(maximum, active)
            try:
                await asyncio.sleep(0)
                return call()
            finally:
                active -= 1

        async def connected_call(call):
            nonlocal admissions
            admissions += 1
            async with gate:
                return await worker(call)

        store = NS(path=NS(is_file=lambda: True), read=initial, snapshot=initial())
        connected = NS(authority=NS(store=store), _call=connected_call)
        library = NS(connected_library=connected, service=NS(_call=worker))
        computers = Computers(NS(data={}), library)
        await asyncio.gather(computers.load(), computers.load())
        self.assertEqual(admissions, 2)
        self.assertEqual(maximum, 1)
        self.assertEqual(computers.snapshot["version"], 2)
