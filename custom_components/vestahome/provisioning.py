"""Explicit single-attempt enablement and bounded hostname resolution."""

import asyncio
import ipaddress
import json
import socket
from urllib.parse import urlsplit

import aiohttp

from .const import MAX_RESPONSE_BYTES, REQUEST_TIMEOUT_SECONDS
from .domain.configuration import ConnectionDraft, InvalidCredential, normalize_origin
from .errors import CannotConnect, DeliveryUncertain, InvalidAuth


async def async_resolve_origin(origin):
    """Resolve only the entered hostname, never scan or claim device identity."""
    origin = normalize_origin(origin)
    parsed = urlsplit(origin)
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            addresses = await asyncio.get_running_loop().getaddrinfo(
                parsed.hostname, parsed.port or 80, family=socket.AF_INET, type=socket.SOCK_STREAM
            )
        address = str(ipaddress.IPv4Address(addresses[0][4][0]))
    except OSError, TimeoutError, ValueError, IndexError:
        raise CannotConnect() from None
    return "http://" + address + (f":{parsed.port}" if parsed.port is not None else "")


async def async_check_origin(origin):
    """Bound resolution and one TCP connect to the entered host; send no API data."""
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            resolved = urlsplit(await async_resolve_origin(origin))
            connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                connection.setblocking(False)
                await asyncio.get_running_loop().sock_connect(
                    connection, (resolved.hostname, resolved.port or 80)
                )
            finally:
                connection.close()
    except OSError, TimeoutError:
        raise CannotConnect() from None


def _pairs(items):
    result = {}
    for name, value in items:
        if name in result:
            raise ValueError()
        result[name] = value
    return result


async def async_enable_local_api(session, origin, token):
    """Consume an explicitly supplied token once; never retry an uncertain POST."""
    token_input = ConnectionDraft(origin, token)
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            async with session.post(
                token_input.origin + "/local-api/enablement",
                headers={
                    "X-Vestaboard-Local-Api-Enablement-Token": token_input.api_key,
                    "Content-Type": "application/json",
                },
                allow_redirects=False,
                raise_for_status=False,
                proxy=None,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS),
                auto_decompress=False,
            ) as response:
                if response.status in (401, 403):
                    raise InvalidAuth()
                if not 200 <= response.status < 300:
                    raise DeliveryUncertain()
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise DeliveryUncertain()
                payload = bytearray()
                async for chunk in response.content.iter_chunked(4096):
                    payload.extend(chunk)
                    if len(payload) > MAX_RESPONSE_BYTES:
                        raise DeliveryUncertain()
                try:
                    result = json.loads(payload, object_pairs_hook=_pairs)
                    if type(result) is not dict or type(result.get("message")) is not str:
                        raise ValueError()
                    return ConnectionDraft(origin, result["apiKey"])
                except ValueError, KeyError, InvalidCredential, RecursionError:
                    raise DeliveryUncertain() from None
    except TimeoutError, aiohttp.ClientError:
        raise DeliveryUncertain() from None


async def async_activate(hass, origin, token):
    """Use the same private HA session policy as normal reads."""
    from .connection import _private_session

    with _private_session(hass) as session:
        return await async_enable_local_api(session, origin, token)
