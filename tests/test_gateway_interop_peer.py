"""Peer lifecycle and fail-closed transport controls; no subprocess/HA/network."""

import base64
import json
import unittest

from tests.gateway_interop_peer import Peer
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class InteropPeerTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.peer = Peer()
        self.ready = await self.peer.start()
        self.addAsyncCleanup(self.peer.close)

    async def test_unresumed_client_cannot_read_seeded_private_library(self):
        request = {
            "version": 1,
            "kind": "library-read",
            "request": "11111111-1111-4111-8111-111111111111",
            "page": "categories",
            "after": None,
            "stamp": None,
        }
        result = await self.peer.command(
            {"op": "exchange", "payload": base64.b64encode(json.dumps(request).encode()).decode()}
        )
        self.assertEqual(result, {"error": "unconfirmed"})
        saved = await self.peer.command({"op": "inspect"})
        self.assertEqual(saved["revision"], 1)
        self.assertEqual(saved["counts"], {"library-read": 1})
        self.assertTrue(saved["payloadPreserved"])
        self.assertTrue(saved["capturePreserved"])

    async def test_invalid_transport_and_unknown_control_cannot_mutate_or_repair(self):
        for value in (
            {"op": "exchange", "payload": "%%%"},
            {"op": "activate-production"},
            {"op": "exchange", "payload": base64.b64encode(b" " * (384 * 1024 + 1)).decode()},
        ):
            with self.assertRaises(ValueError):
                await self.peer.command(value)
        saved = await self.peer.command({"op": "inspect"})
        self.assertEqual(saved["counts"], {})
        self.assertEqual(saved["name"], "Interop original")
        self.assertEqual(saved["revision"], 1)
        self.assertNotIn("token", self.ready)
