"""Bounded TLS byte stream over a binary WebSocket carrier."""

import ssl

PROTOCOL = "vestahome-gateway-v1"
NETWORK_LIMIT = 65536


class GuidedGatewayStream:
    """Translate one serialized TLS session without exposing pre-handshake plaintext."""

    def __init__(self, context, receive, send):
        self._incoming = ssl.MemoryBIO()
        self._outgoing = ssl.MemoryBIO()
        self._tls = context.wrap_bio(self._incoming, self._outgoing, server_side=True)
        self._receive, self._send = receive, send
        self._ready = False

    async def _flush(self):
        while self._outgoing.pending:
            await self._send(self._outgoing.read(NETWORK_LIMIT))

    async def _drive(self, operation):
        while True:
            try:
                result = operation()
            except ssl.SSLWantReadError:
                await self._flush()
                chunk = await self._receive()
                if type(chunk) is not bytes or not 0 < len(chunk) <= NETWORK_LIMIT:
                    raise EOFError("Secure gateway carrier closed or invalid") from None
                self._incoming.write(chunk)
            except ssl.SSLWantWriteError:
                await self._flush()
            else:
                await self._flush()
                return result

    async def authenticate(self):
        """Finish TLS and require the exact gateway ALPN before admitting inner traffic."""
        if self._ready:
            raise RuntimeError("Secure gateway already authenticated")
        await self._drive(self._tls.do_handshake)
        if self._tls.selected_alpn_protocol() != PROTOCOL:
            raise ssl.SSLError("Secure gateway protocol was not negotiated")
        self._ready = True

    async def read(self, size):
        if not self._ready or type(size) is not int or not 0 < size <= NETWORK_LIMIT:
            raise ValueError("Invalid secure gateway read")
        return await self._drive(lambda: self._tls.read(size))

    async def write(self, data):
        if not self._ready or type(data) is not bytes or not 0 < len(data) <= NETWORK_LIMIT:
            raise ValueError("Invalid secure gateway write")
        sent = await self._drive(lambda: self._tls.write(data))
        if sent != len(data):
            raise ssl.SSLError("Incomplete secure gateway write")
