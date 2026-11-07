"""Whole-message serialization across concurrent guided gateway writers."""

import asyncio
import struct
import unittest

from custom_components.vestahome.guided_gateway_websocket import GuidedGatewayWebSocket
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class FrameStream:
    def __init__(self):
        self.data = b"\x88\x80abcd"
        self.writes = []
        self.entered, self.release = asyncio.Event(), asyncio.Event()

    async def read(self, size):
        result, self.data = self.data[:size], self.data[size:]
        return result

    async def write(self, data):
        self.writes.append(data)
        if len(self.writes) == 1:
            self.entered.set()
            await self.release.wait()


def frames(data):
    result = []
    while data:
        opcode, length = data[:2]
        data = data[2:]
        if length >= 126:
            count = 2 if length == 126 else 8
            length = int.from_bytes(data[:count], "big")
            data = data[count:]
        payload, data = data[:length], data[length:]
        if len(payload) != length:
            raise AssertionError("Interleaved or incomplete frame")
        result.append((opcode, payload))
    return result


class GuidedGatewayFrameTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_concurrent_large_message_and_reply_do_not_interleave(self):
        stream = FrameStream()
        socket = GuidedGatewayWebSocket(stream)
        first = asyncio.create_task(socket.send("a" * (128 * 1024)))
        await asyncio.wait_for(stream.entered.wait(), 2)
        second = asyncio.create_task(socket.send("reply"))
        try:
            self.assertEqual(stream.writes, [struct.pack("!BBQ", 0x81, 127, 128 * 1024)])
        finally:
            stream.release.set()
        await asyncio.wait_for(asyncio.gather(first, second), 2)
        self.assertEqual(
            frames(b"".join(stream.writes)),
            [(0x81, b"a" * (128 * 1024)), (0x81, b"reply")],
        )

    async def test_partial_frame_finishes_before_close_and_queued_reply_is_retired(self):
        stream = FrameStream()
        socket = GuidedGatewayWebSocket(stream)
        first = asyncio.create_task(socket.send("a" * (128 * 1024)))
        await asyncio.wait_for(stream.entered.wait(), 2)
        second = asyncio.create_task(socket.send("reply"))
        closed = asyncio.create_task(socket.receive())
        try:
            self.assertEqual(stream.writes, [struct.pack("!BBQ", 0x81, 127, 128 * 1024)])
        finally:
            stream.release.set()
        results = await asyncio.wait_for(
            asyncio.gather(first, second, closed, return_exceptions=True), 2
        )
        self.assertIsNone(results[0])
        self.assertIsInstance(results[1], EOFError)
        self.assertIsNone(results[2])
        self.assertEqual(
            frames(b"".join(stream.writes)), [(0x81, b"a" * (128 * 1024)), (0x88, b"")]
        )
