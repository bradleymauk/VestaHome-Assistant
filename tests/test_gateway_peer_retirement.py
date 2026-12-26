"""Exercise the paired Import peer's physical publication and actor retirement."""

import unittest
from uuid import uuid4

from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from tests.gateway_interop_peer import Peer
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class GatewayPeerRetirementTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_import_peer_retires_flagship_publication_actor(self):
        await self.check_peer_retirement(note=False)

    async def test_import_peer_retires_note_publication_actor(self):
        await self.check_peer_retirement(note=True)

    async def check_peer_retirement(self, *, note):
        peer = Peer()
        self.addAsyncCleanup(peer.close)
        await peer.start()
        setup = await peer.command({"op": "import-interop-start"})
        fixture = peer.native_import
        profile = fixture.source | {"special_bit": "Heart"}
        if note:
            profile["device_type"] = "Note"
        review = await fixture.review(profile=profile)
        target = (await fixture.commit(review))["target"]
        ready = await peer.command(
            {"op": "import-interop-prepare-retirement", "target": target, "note": note}
        )
        self.assertEqual(ready, {"ready": True})
        settings = await fixture.exchange(dict(version=2, op="board_settings", **setup))
        self.assertEqual(settings["snapshot"]["coordinator"], peer.fixture.identity.coordinator)
        self.assertEqual(settings["snapshot"]["history"], peer.fixture.identity.history)
        pending = await fixture.exchange(
            dict(version=2, op="rotation_publish_pending", target=target, **setup)
        )
        self.assertIsNone(pending)
        frame = NoteMessage.blank() if note else LogicalMessage.blank()
        seed = dict(collection=setup["collection"], operation=str(uuid4()))
        prepared = await fixture.exchange(
            dict(
                version=2,
                op="publish_prepare",
                target=target,
                message=encode(frame),
                options={},
                **seed,
            )
        )
        seed["permit"] = prepared["permit"]
        result = await fixture.exchange(
            dict(version=2, op="publish_execute", confirmed=False, **seed)
        )
        self.assertEqual(result["target"], target)
        self.assertEqual(fixture.publication, seed)
        original = await fixture.send("alice", "publish_original", **seed)
        self.assertEqual(original["permit"], seed["permit"])
        self.assertEqual(original["target"], target)
        self.assertEqual(original["state"], "published")
        self.assertEqual(
            await peer.command({"op": "import-interop-retire-actor"}), {"replaced": True}
        )
