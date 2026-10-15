"""Read-only bounded Local API transport. No enablement or publish side effects."""

import asyncio

import aiohttp

from ._protocol import decode_message
from .const import MAX_RESPONSE_BYTES, REQUEST_TIMEOUT_SECONDS
from .domain.configuration import ConnectionDraft
from .domain.message import LogicalMessage
from .errors import CannotConnect, InvalidAuth, LocalApiError


async def async_read_message(
    session: aiohttp.ClientSession, draft: ConnectionDraft
) -> LogicalMessage:
    """Read with a borrowed session; cancellation is never translated/retried."""
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            async with session.get(
                draft.origin + "/local-api/message",
                headers={"X-Vestaboard-Local-Api-Key": draft.api_key},
                allow_redirects=False,
                proxy=None,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS),
                auto_decompress=False,
            ) as response:
                if response.status in (401, 403):
                    raise InvalidAuth()
                if (
                    response.status != 200
                    or response.headers.get("Content-Encoding", "identity") != "identity"
                ):
                    raise LocalApiError()
                payload = bytearray()
                async for chunk in response.content.iter_chunked(4096):
                    payload.extend(chunk)
                    if len(payload) > MAX_RESPONSE_BYTES:
                        raise LocalApiError()
                return decode_message(bytes(payload))
    except TimeoutError, aiohttp.ClientError:
        raise CannotConnect() from None
