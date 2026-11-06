"""Restricted inner WebSocket profile for the authenticated gateway carrier."""

import struct

from .guided_gateway_stream import NETWORK_LIMIT

MAX_MESSAGE_BYTES = 512 * 1024
_TEXT = 0x81
_CLOSE = 0x88


class GuidedGatewayWebSocket:
    """One uncompressed final text message per command, plus normal close."""

    def __init__(self, stream):
        self._stream = stream

    async def _exact(self, size):
        data = bytearray()
        while len(data) < size:
            chunk = await self._stream.read(min(size - len(data), NETWORK_LIMIT))
            if not chunk:
                raise EOFError("Secure gateway WebSocket closed")
            data.extend(chunk)
        return data

    async def receive(self):
        first, second = await self._exact(2)
        if first not in (_TEXT, _CLOSE) or not second & 0x80:
            raise ValueError("Invalid secure gateway WebSocket frame")
        size = second & 0x7F
        if first == _CLOSE and size >= 126:
            raise ValueError("Invalid secure gateway close frame")
        if size >= 126:
            minimum = 126 if size == 126 else 65536
            size = int.from_bytes(await self._exact(2 if size == 126 else 8), "big")
            if size < minimum or size > MAX_MESSAGE_BYTES:
                raise ValueError("Invalid secure gateway message length")
        mask = await self._exact(4)
        payload = await self._exact(size)
        for index, value in enumerate(payload):
            payload[index] = value ^ mask[index % 4]
        if first == _CLOSE:
            if size == 1:
                raise ValueError("Invalid secure gateway close payload")
            await self._stream.write(bytes((_CLOSE, size)) + payload)
            return None
        if not payload:
            raise ValueError("Empty secure gateway message")
        return payload.decode("utf-8")

    async def send(self, message):
        data = message.encode("utf-8")
        size = len(data)
        if not 0 < size <= MAX_MESSAGE_BYTES:
            raise ValueError("Invalid secure gateway message length")
        if size < 126:
            header = bytes((_TEXT, size))
        elif size <= 65535:
            header = struct.pack("!BBH", _TEXT, 126, size)
        else:
            header = struct.pack("!BBQ", _TEXT, 127, size)
        await self._stream.write(header)
        for offset in range(0, size, NETWORK_LIMIT):
            await self._stream.write(data[offset : offset + NETWORK_LIMIT])
