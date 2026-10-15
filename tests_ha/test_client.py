"""Fake HTTP context/stream tests: no socket, DNS, key store or device access."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from custom_components.vestahome.client import async_read_message
from custom_components.vestahome.connection import async_verify_connection
from custom_components.vestahome.domain.configuration import ConnectionDraft
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import CannotConnect, InvalidAuth, LocalApiError

DRAFT = ConnectionDraft("http://synthetic.invalid:7000", "synthetic-private-key")
PAYLOAD = json.dumps([[0] * 22 for _ in range(6)]).encode()


def fake_session(chunks=(PAYLOAD,), status=200, headers=None, failure=None):
    async def stream(size):
        assert size == 4096
        for chunk in chunks:
            yield chunk
        if failure:
            raise failure

    response = MagicMock(status=status, headers=headers or {})
    response.content.iter_chunked.side_effect = stream
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=response)
    context.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.get.return_value = context
    return session, context


async def test_read_is_logical_bounded_get_and_request_scoped_key():
    session, context = fake_session(chunks=(PAYLOAD[:10], PAYLOAD[10:]))
    assert await async_read_message(session, DRAFT) == LogicalMessage.blank()
    args, kwargs = session.get.call_args
    assert args == (DRAFT.origin + "/local-api/message",)
    assert kwargs["headers"] == {"X-Vestaboard-Local-Api-Key": DRAFT.api_key}
    assert kwargs["allow_redirects"] is False
    assert kwargs["proxy"] is None
    assert kwargs["auto_decompress"] is False
    assert kwargs["timeout"].total == 8
    session.close.assert_not_called()
    context.__aexit__.assert_awaited_once()


@pytest.mark.parametrize(
    "status, error",
    [
        (401, InvalidAuth),
        (403, InvalidAuth),
        (302, LocalApiError),
        (500, LocalApiError),
        (204, LocalApiError),
    ],
)
async def test_status_never_reads_or_retries_error_body(status, error):
    session, context = fake_session(status=status)
    with pytest.raises(error):
        await async_read_message(session, DRAFT)
    context.__aenter__.return_value.content.iter_chunked.assert_not_called()
    session.get.assert_called_once()


@pytest.mark.parametrize(
    "chunks, headers",
    [
        ((b"x" * 16384, b"x"), {}),
        ((b"private-body",), {}),
        ((PAYLOAD,), {"Content-Encoding": "gzip"}),
    ],
)
async def test_invalid_or_oversized_stream_is_rejected_and_context_exited(chunks, headers):
    session, context = fake_session(chunks=chunks, headers=headers)
    with pytest.raises(LocalApiError) as caught:
        await async_read_message(session, DRAFT)
    assert "private" not in str(caught.value)
    context.__aexit__.assert_awaited_once()


@pytest.mark.parametrize(
    "error",
    [TimeoutError("synthetic-private-key"), aiohttp.ClientConnectionError("synthetic-private-key")],
)
async def test_transport_failure_is_redacted_and_not_retried(error):
    session, context = fake_session(failure=error)
    with pytest.raises(CannotConnect) as caught:
        await async_read_message(session, DRAFT)
    assert str(caught.value) == "cannot_connect"
    assert caught.value.__suppress_context__
    session.get.assert_called_once()
    context.__aexit__.assert_awaited_once()


async def test_task_cancellation_propagates_and_releases_response():
    session, context = fake_session(failure=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await async_read_message(session, DRAFT)
    context.__aexit__.assert_awaited_once()


async def test_deadline_bounds_an_unresponsive_body():
    session, context = fake_session()

    async def stalled_stream(size):
        await asyncio.Event().wait()
        yield b"unreachable"

    context.__aenter__.return_value.content.iter_chunked.side_effect = stalled_stream
    with patch("custom_components.vestahome.client.REQUEST_TIMEOUT_SECONDS", 0.01):
        with pytest.raises(CannotConnect):
            await async_read_message(session, DRAFT)
    context.__aexit__.assert_awaited_once()


async def test_session_policy_and_detachment_on_failure(hass):
    session = MagicMock()
    with (
        patch(
            "custom_components.vestahome.connection.async_create_clientsession",
            return_value=session,
        ) as factory,
        patch(
            "custom_components.vestahome.connection.async_read_message", side_effect=CannotConnect()
        ),
    ):
        with pytest.raises(CannotConnect):
            await async_verify_connection(hass, DRAFT)
    assert factory.call_args.kwargs["trust_env"] is False
    assert factory.call_args.kwargs["auto_cleanup"] is False
    assert isinstance(factory.call_args.kwargs["cookie_jar"], aiohttp.DummyCookieJar)
    session.detach.assert_called_once()
