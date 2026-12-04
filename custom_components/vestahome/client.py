"""Bounded Local API transport; publishes require explicit logical input."""

import asyncio

import aiohttp

from ._protocol import decode_message, decode_note_message, encode_message, encode_note_message
from .const import MAX_RESPONSE_BYTES, REQUEST_TIMEOUT_SECONDS
from .domain.configuration import ConnectionDraft
from .domain.message import LogicalMessage, NoteMessage
from .errors import CannotConnect, DeliveryUncertain, InvalidAuth, LocalApiError


async def async_send_message(
    session: aiohttp.ClientSession,
    draft: ConnectionDraft,
    message: LogicalMessage,
    *,
    strategy=None,
    step_interval_ms=None,
    step_size=None,
) -> None:
    """One POST acknowledgement, never proof of physical display or a retry loop."""
    payload = encode_message(
        message, strategy=strategy, step_interval_ms=step_interval_ms, step_size=step_size
    )
    await _async_send_payload(session, draft, payload)


async def async_send_note_message(
    session: aiohttp.ClientSession, draft: ConnectionDraft, message: NoteMessage
) -> None:
    """Send one Note frame through its own enabled Local API connection."""
    await _async_send_payload(session, draft, encode_note_message(message))


async def _async_send_payload(session, draft, payload):
    """Private encoded-byte boundary, shared with the HA-owned session adapter."""
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            async with session.post(
                draft.origin + "/local-api/message",
                data=payload,
                headers={
                    "X-Vestaboard-Local-Api-Key": draft.api_key,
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
                    raise LocalApiError()
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise DeliveryUncertain()
                # No acknowledgement-body schema is published. Consume bounded
                # bytes, never parse/retain/log an invented response contract.
                size = 0
                async for chunk in response.content.iter_chunked(4096):
                    size += len(chunk)
                    if size > MAX_RESPONSE_BYTES:
                        raise DeliveryUncertain()
    except TimeoutError, aiohttp.ClientError:
        # Includes connect failures: conservatively do not promise non-delivery
        # or automatically repeat a request without an idempotency contract.
        raise DeliveryUncertain() from None


async def async_read_message(
    session: aiohttp.ClientSession, draft: ConnectionDraft
) -> LogicalMessage:
    """Read with a borrowed session; cancellation is never translated/retried."""
    return await _async_read(session, draft, decode_message)


async def async_read_note_message(
    session: aiohttp.ClientSession, draft: ConnectionDraft
) -> NoteMessage:
    """Read a complete Note frame using a borrowed session."""
    return await _async_read(session, draft, decode_note_message)


async def _async_read(session, draft, decode):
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
                return decode(bytes(payload))
    except TimeoutError, aiohttp.ClientError:
        raise CannotConnect() from None
