"""LAN carrier candidate. Native Home Assistant authentication remains authoritative."""

import asyncio

from aiohttp import (
    ClientError,
    ClientTimeout,
    ClientWSTimeout,
    TraceConfig,
    WSMsgType,
    web,
)
from homeassistant.components.http import HomeAssistantView

from .connection import _private_session
from .guided_enrollment_http import _local, loopback_http_port
from .guided_enrollment_identity import InstallationKey
from .guided_gateway_relay import relay_guided_gateway
from .guided_gateway_stream import NETWORK_LIMIT, GuidedGatewayStream
from .guided_gateway_tls import installation_context
from .guided_gateway_websocket import MAX_MESSAGE_BYTES, GuidedGatewayWebSocket

_MAX_CLIENTS = 8


async def _deny_redirect(_session, _context, _parameters):
    raise ValueError("Secure gateway upstream does not follow redirects")


class _NativePeer:
    def __init__(self, socket):
        self._socket = socket

    async def receive(self):
        result = await self._socket.receive()
        if result.type != WSMsgType.TEXT:
            raise EOFError("Native gateway connection closed")
        return result.data

    async def send(self, data):
        await self._socket.send_str(data)


class GuidedGatewayView(HomeAssistantView):
    """Serve one pinned TLS session over an admitted private IPv4 connection."""

    url = "/api/vestahome/gateway/secure"
    name = "api:vestahome:gateway:secure"
    requires_auth = False

    def __init__(self, hass, generation):
        self._hass = hass
        self._generation = generation
        self._clients = 0

    async def get(self, request):
        generation = self._generation()
        peer = request.transport.get_extra_info("peername") if request.transport else None
        port = loopback_http_port(self._hass)
        if (
            generation is None
            or self._hass.is_stopping
            or port is None
            or type(peer) is not tuple
            or not peer
            or not _local(peer[0])
            or not _local(request.remote)
            or "Origin" in request.headers
        ):
            raise web.HTTPForbidden()
        if self._clients >= _MAX_CLIENTS:
            raise web.HTTPTooManyRequests()
        self._clients += 1
        try:
            return await self._serve(request, generation, port)
        finally:
            self._clients -= 1

    async def _serve(self, request, generation, port):
        stream = None
        carrier = web.WebSocketResponse(
            compress=False, max_msg_size=NETWORK_LIMIT, receive_timeout=900, timeout=2
        )

        def check():
            if self._hass.is_stopping or self._generation() is not generation:
                raise EOFError("Secure gateway generation retired")

        async def receive():
            check()
            result = await carrier.receive()
            check()
            return result.data if result.type == WSMsgType.BINARY else None

        async def send(data):
            check()
            await carrier.send_bytes(data)

        try:
            async with asyncio.timeout(5):
                installation = InstallationKey(self._hass.config.path("vestahome-guided-identity"))
                context = await self._hass.async_add_executor_job(
                    installation_context, installation
                )
                check()
                await carrier.prepare(request)
                stream = GuidedGatewayStream(context, receive, send)
                await stream.authenticate()
            trace = TraceConfig()
            trace.on_request_redirect.append(_deny_redirect)
            with _private_session(
                self._hass, timeout=ClientTimeout(total=5), trace_configs=[trace]
            ) as session:
                async with session.ws_connect(
                    f"ws://127.0.0.1:{port}/api/websocket",
                    max_msg_size=MAX_MESSAGE_BYTES,
                    # Observation may be legitimately silent. The relay still
                    # bounds ordinary command replies and the outer idle carrier.
                    timeout=ClientWSTimeout(ws_receive=None, ws_close=2),
                ) as upstream:
                    await relay_guided_gateway(
                        GuidedGatewayWebSocket(stream), _NativePeer(upstream)
                    )
        except (
            ClientError,
            EOFError,
            OSError,
            RecursionError,
            TimeoutError,
            ValueError,
        ):
            if not carrier.prepared:
                raise web.HTTPServiceUnavailable() from None
        finally:
            if stream is not None:
                await stream.aclose()
            if carrier.prepared:
                await carrier.close()
        return carrier
