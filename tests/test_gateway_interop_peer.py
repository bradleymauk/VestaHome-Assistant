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

    async def test_connected_setup_attaches_actual_role_bound_owner_once_without_granting_resume(
        self,
    ):
        setup = await self.peer.command({"op": "connected-setup"})
        self.assertIsNotNone(self.peer.library.connected_library)
        self.assertEqual(set(setup), {"collection", "first", "second", "hidden", "rotation"})
        with self.assertRaisesRegex(ValueError, "fixture_connected_already_initialized"):
            await self.peer.command({"op": "connected-setup"})
        request = dict(version=2, op="metadata_capabilities", collection=setup["collection"])
        denied = await self.peer.command(
            {"op": "exchange", "payload": base64.b64encode(json.dumps(request).encode()).decode()}
        )
        self.assertEqual(denied["error"], "unconfirmed")
        self.assertEqual(set(denied), {"error", "failure"})
        self.assertTrue(denied["failure"].startswith("GatewayAuthorizationError:"))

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
        self.assertEqual(result["error"], "unconfirmed")
        self.assertEqual(set(result), {"error", "failure"})
        self.assertTrue(result["failure"].startswith("ApprovalError:"))
        saved = await self.peer.command({"op": "inspect"})
        self.assertEqual(saved["revision"], 1)
        self.assertEqual(saved["counts"], {"library-read": 1})
        self.assertTrue(saved["payloadPreserved"])
        self.assertTrue(saved["capturePreserved"])

    async def test_peer_delta_controls_are_bound_to_disposable_connected_fixture(self):
        setup = await self.peer.command({"op": "connected-setup", "delta_boards": 0})
        edited = await self.peer.command(
            dict(op="peer-library-edit", identity=setup["hidden"], revision="2", kind="rename")
        )
        self.assertEqual(edited["references"], [[setup["hidden"], "3"]])
        edited = await self.peer.command(
            dict(op="peer-library-edit", identity=setup["hidden"], revision="3", kind="tags")
        )
        self.assertEqual(edited["references"], [[setup["hidden"], "4"]])
        self.assertEqual(
            await self.peer.command({"op": "peer-library-fault", "kind": "history"}), {}
        )
        self.assertEqual(len(self.peer.library.connected_library.repository.peer_changes), 0)
        self.assertEqual(
            await self.peer.command({"op": "peer-library-fault", "kind": "authority"}), {}
        )
        with self.assertRaisesRegex(ValueError, "fixture_peer_edit"):
            await self.peer.command(
                dict(op="peer-library-edit", identity=setup["second"], revision="4", kind="unknown")
            )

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

    async def test_edit_capture_uses_controlled_clock_even_when_time_does_not_advance(self):
        service = self.peer.library.service
        original = self.peer.original
        for name, advance in (("Same clock", False), ("Advanced clock", True)):
            if advance:
                self.assertEqual(
                    await self.peer.command({"op": "advance-library-clock"}), {"advanced": True}
                )
            item = await service.async_get(self.peer.identity)
            args = (item.id, item.revision, name, item.category_id)
            token = await service.async_prepare("edit", *args)
            await service.async_execute(token, "edit", *args)
            saved = await service.async_get(item.id)
            self.assertEqual(saved.revision, item.revision + 1)
            self.assertEqual(saved.message, original.message)
            self.assertEqual(saved.captured_utc == original.captured_utc, not advance)
