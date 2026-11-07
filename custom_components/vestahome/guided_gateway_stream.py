"""Bounded TLS byte stream over a binary WebSocket carrier."""

import asyncio
import contextvars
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
        self._lock = asyncio.Lock()
        self._input = None
        self._output = None
        self._closing = None
        self._closed = False
        self._drivers = set()

    def _check(self):
        if self._closed:
            raise EOFError("Secure gateway stream retired")

    async def _feed(self):
        self._check()
        chunk = await self._receive()
        if type(chunk) is not bytes or not 0 < len(chunk) <= NETWORK_LIMIT:
            raise EOFError("Secure gateway carrier closed or invalid")
        async with self._lock:
            self._check()
            self._incoming.write(chunk)

    async def _flush(self):
        while self._outgoing.pending:
            self._check()
            self._output = asyncio.create_task(
                self._send(self._outgoing.read(NETWORK_LIMIT)), context=contextvars.Context()
            )
            await asyncio.shield(self._output)

    async def _drive(self, operation):
        self._check()
        drained = asyncio.get_running_loop().create_future()
        self._drivers.add(drained)
        try:
            while True:
                async with self._lock:
                    self._check()
                    if self._input is not None and self._input.done():
                        self._input.result()
                    try:
                        result = operation()
                    except ssl.SSLWantReadError:
                        await self._flush()
                        self._check()
                        if self._input is None or self._input.done():
                            self._input = asyncio.create_task(
                                self._feed(), context=contextvars.Context()
                            )
                        incoming = self._input
                    except ssl.SSLWantWriteError:
                        if not self._outgoing.pending:
                            raise ssl.SSLError("Secure gateway TLS made no progress") from None
                        await self._flush()
                        continue
                    else:
                        await self._flush()
                        self._check()
                        return result
                # SSL/BIO ownership must not cover a potentially idle carrier
                # read: upstream observation events still need to write TLS.
                await asyncio.shield(incoming)
        except BaseException:
            self._closed = True
            raise
        finally:
            self._drivers.remove(drained)
            drained.set_result(None)

    async def aclose(self):
        """Retire admission and retain cancellation/drain of actual carrier I/O."""
        self._closed = True
        if self._closing is None:
            self._closing = asyncio.create_task(self._close(), context=contextvars.Context())
        await asyncio.shield(self._closing)

    async def _close(self):
        tasks = tuple(task for task in (self._input, self._output) if task is not None)
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self._drivers:
            await asyncio.gather(*tuple(self._drivers))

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
