"""Synthetic framing tests for the gateway's TLS-only inner profile."""

import asyncio
import json
import struct
import unittest

from custom_components.vestahome.guided_gateway_relay import relay_guided_gateway
from custom_components.vestahome.guided_gateway_websocket import (
    MAX_MESSAGE_BYTES,
    GuidedGatewayWebSocket,
)
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class FakeStream:
    def __init__(self, data=b""):
        self.data = data
        self.writes = []

    async def read(self, size):
        result, self.data = self.data[:size], self.data[size:]
        return result

    async def write(self, data):
        self.writes.append(data)


class GuidedGatewayWebSocketTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_masked_utf8_and_bounded_server_response(self):
        mask = b"abcd"
        text = "synthetic café"
        data = text.encode()
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(data))
        stream = FakeStream(bytes((0x81, 0x80 + len(data))) + mask + masked)
        socket = GuidedGatewayWebSocket(stream)
        self.assertEqual(await socket.receive(), text)
        await socket.send("a" * 65536)
        self.assertEqual(stream.writes[0], struct.pack("!BBQ", 0x81, 127, 65536))
        self.assertEqual(len(stream.writes[1]), 65536)

    async def test_invalid_frames_fail_before_accepting_payload(self):
        for frame in (
            bytes((0x81, 1)),
            bytes((0x82, 0x81)),
            bytes((0x81, 0xFE, 0, 125)),
            struct.pack("!BBQ", 0x81, 0xFF, MAX_MESSAGE_BYTES + 1),
        ):
            with self.subTest(frame=frame), self.assertRaises(ValueError):
                await GuidedGatewayWebSocket(FakeStream(frame)).receive()

    async def test_ping_is_answered_locally_before_the_next_text_frame(self):
        stream = FakeStream(b"\x89\x81abcd" + bytes((ord("p") ^ ord("a"),)) + b"\x81\x81abcd\x19")
        socket = GuidedGatewayWebSocket(stream)
        self.assertEqual(await socket.receive(), "x")
        self.assertEqual(stream.writes, [b"\x8a\x01p"])


class RelayPeer:
    def __init__(self, incoming, *, linger=False):
        self.incoming = iter(incoming)
        self.sent = []
        self.linger = linger

    async def receive(self):
        if (message := next(self.incoming, None)) is not None:
            return json.dumps(message)
        if self.linger:
            await asyncio.Future()
        return None

    async def send(self, raw):
        self.sent.append(json.loads(raw))


class GuidedGatewayRelayTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_only_existing_gateway_commands_reach_authenticated_ha(self):
        auth = {"type": "auth", "access_token": "synthetic"}
        compatibility = {"id": 1, "type": "vestahome/connection/check", "version": 1}
        command = {"id": 2, "type": "vestahome/gateway/client", "payload": "{}"}
        replies = [
            {"type": "auth_required"},
            {"type": "auth_ok"},
            {"id": 1, "type": "result", "success": True},
            {"id": 2, "type": "result", "success": True},
        ]
        upstream = RelayPeer(replies, linger=True)
        client = RelayPeer([auth, compatibility, command, {"id": 3, "type": "get_states"}])
        with self.assertRaisesRegex(ValueError, "out of scope"):
            await relay_guided_gateway(client, upstream)
        self.assertEqual(upstream.sent, [auth, compatibility, command])
        self.assertEqual(client.sent, replies)
