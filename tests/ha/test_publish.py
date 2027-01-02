"""Fake POST acknowledgement/validation/lifetime tests, never board delivery."""

import asyncio
import json
import socket
from unittest.mock import MagicMock, patch

import aiohttp
import pytest

from custom_components.vestahome.connection import async_publish_message
from custom_components.vestahome.domain.configuration import ConnectionDraft
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import (
    DeliveryUncertain,
    InvalidAuth,
    InvalidPublishMessage,
    InvalidTransition,
    LocalApiError,
)
from tests.ha.test_client import fake_session

DRAFT = ConnectionDraft("http://synthetic.invalid:7000", "synthetic-private-key")
BLANK = LogicalMessage.blank()
FACTORY = "custom_components.vestahome.connection.async_create_clientsession"


async def publish_with_session(session, draft, message, **options):
    with patch(FACTORY, return_value=session):
        await async_publish_message(None, draft, message, **options)


def post_session(**kwargs):
    session, context = fake_session(**kwargs)
    session.post.return_value = context
    return session, context


@pytest.mark.parametrize("status", [200, 201, 202, 204, 299])
async def test_one_post_acknowledgement_is_not_a_readback_or_retry(status):
    session, context = post_session(status=status, chunks=(b"opaque-acknowledgement",))
    assert await publish_with_session(session, DRAFT, BLANK) is None
    args, options = session.post.call_args
    assert args == (DRAFT.origin + "/local-api/message",)
    assert json.loads(options["data"]) == [[0] * 22 for _ in range(6)]
    assert options["headers"] == {
        "X-Vestaboard-Local-Api-Key": DRAFT.api_key,
        "Content-Type": "application/json",
    }
    assert options["allow_redirects"] is False
    assert options["raise_for_status"] is False
    assert options["proxy"] is None
    assert options["auto_decompress"] is False
    assert options["timeout"].total == 8
    session.post.assert_called_once()
    session.get.assert_not_called()
    session.close.assert_not_called()
    context.__aexit__.assert_awaited_once()


async def test_optional_transition_is_encoded_privately():
    session, _ = post_session(chunks=())
    await publish_with_session(session, DRAFT, BLANK, strategy="random", step_size=3)
    assert json.loads(session.post.call_args.kwargs["data"]) == {
        "characters": [[0] * 22 for _ in range(6)],
        "strategy": "random",
        "step_size": 3,
    }


@pytest.mark.parametrize("value", ["Filled"])
async def test_unsupported_glyph_prevents_any_request_or_session(hass, value):
    message = LogicalMessage(tuple((value,) * 22 for _ in range(6)))
    session = MagicMock()
    with pytest.raises(InvalidPublishMessage):
        await publish_with_session(session, DRAFT, message)
    session.post.assert_not_called()
    with patch(FACTORY) as factory:
        with pytest.raises(InvalidPublishMessage):
            await async_publish_message(hass, DRAFT, message)
        factory.assert_not_called()


async def test_invalid_transition_prevents_session_allocation(hass):
    with patch(FACTORY) as factory:
        with pytest.raises(InvalidTransition):
            await async_publish_message(hass, DRAFT, BLANK, strategy="private-invalid")
        factory.assert_not_called()


@pytest.mark.parametrize(
    "status,error",
    [
        (401, InvalidAuth),
        (403, InvalidAuth),
        (302, LocalApiError),
        (429, LocalApiError),
        (500, LocalApiError),
    ],
)
async def test_error_status_is_safe_and_not_followed_read_or_retried(status, error):
    session, context = post_session(status=status, chunks=(b"private-body",))
    with pytest.raises(error) as caught:
        await publish_with_session(session, DRAFT, BLANK)
    assert "private" not in str(caught.value)
    session.post.assert_called_once()
    session.get.assert_not_called()
    context.__aenter__.return_value.content.iter_chunked.assert_not_called()
    context.__aexit__.assert_awaited_once()


@pytest.mark.parametrize(
    "error", [TimeoutError("private-key"), aiohttp.ClientConnectionError("private-key")]
)
async def test_transport_failure_is_uncertain_without_retry(error):
    session, context = post_session(chunks=(), failure=error)
    with pytest.raises(DeliveryUncertain) as caught:
        await publish_with_session(session, DRAFT, BLANK)
    assert str(caught.value) == "delivery_uncertain"
    assert caught.value.__suppress_context__
    session.post.assert_called_once()
    context.__aexit__.assert_awaited_once()


@pytest.mark.parametrize(
    "chunks,headers", [((b"x" * 16384, b"x"), {}), ((b"private",), {"Content-Encoding": "gzip"})]
)
async def test_unadmitted_success_response_is_uncertain(chunks, headers):
    session, context = post_session(chunks=chunks, headers=headers)
    with pytest.raises(DeliveryUncertain):
        await publish_with_session(session, DRAFT, BLANK)
    session.post.assert_called_once()
    context.__aexit__.assert_awaited_once()


async def test_exact_acknowledgement_budget_and_empty_body_are_admitted():
    for chunks in ((), (b"x" * 16384,)):
        session, context = post_session(chunks=chunks)
        await publish_with_session(session, DRAFT, BLANK)
        context.__aexit__.assert_awaited_once()


async def test_post_cancellation_propagates_without_retry():
    session, context = post_session(chunks=(), failure=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await publish_with_session(session, DRAFT, BLANK)
    session.post.assert_called_once()
    context.__aexit__.assert_awaited_once()


@pytest.mark.parametrize(
    "failure,expected",
    [
        (TimeoutError("private"), DeliveryUncertain),
        (aiohttp.ClientConnectionError("private"), DeliveryUncertain),
        (asyncio.CancelledError(), asyncio.CancelledError),
    ],
)
async def test_failure_before_response_headers_is_never_retried(failure, expected):
    session, context = post_session()
    context.__aenter__.side_effect = failure
    with pytest.raises(expected):
        await publish_with_session(session, DRAFT, BLANK)
    session.post.assert_called_once()
    context.__aexit__.assert_not_awaited()


async def test_wrapper_sends_then_detaches_without_a_verification_read(hass):
    session, context = post_session(chunks=())
    with patch(FACTORY, return_value=session):
        await async_publish_message(hass, DRAFT, BLANK, strategy="row")
    session.post.assert_called_once()
    session.get.assert_not_called()
    context.__aexit__.assert_awaited_once()
    session.detach.assert_called_once()


async def test_total_deadline_covers_stalled_acknowledgement():
    session, context = post_session()

    async def stalled(_size):
        await asyncio.Event().wait()
        yield b"unreachable"

    context.__aenter__.return_value.content.iter_chunked.side_effect = stalled
    with patch("custom_components.vestahome.client.REQUEST_TIMEOUT_SECONDS", 0.01):
        with pytest.raises(DeliveryUncertain):
            await publish_with_session(session, DRAFT, BLANK)
    context.__aexit__.assert_awaited_once()


@pytest.mark.parametrize(
    "failure", [None, DeliveryUncertain(), InvalidAuth(), asyncio.CancelledError()]
)
async def test_private_session_policy_and_release_on_every_exit(hass, failure):
    session = MagicMock()
    with (
        patch(FACTORY, return_value=session) as factory,
        patch(
            "custom_components.vestahome.connection._async_send_payload", side_effect=failure
        ) as send,
    ):
        if failure is None:
            await async_publish_message(hass, DRAFT, BLANK)
        else:
            with pytest.raises(type(failure)):
                await async_publish_message(hass, DRAFT, BLANK)
    assert factory.call_args.kwargs["family"] == socket.AF_INET
    assert factory.call_args.kwargs["trust_env"] is False
    assert factory.call_args.kwargs["auto_cleanup"] is False
    assert isinstance(factory.call_args.kwargs["cookie_jar"], aiohttp.DummyCookieJar)
    assert send.await_count == 1
    session.detach.assert_called_once()
    session.close.assert_not_called()
