"""Actual HA command dispatch using memory-backed connections, never a server."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome import async_setup
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import DeliveryUncertain, InvalidAuth
from custom_components.vestahome.websocket import SEND_COMMAND

VERIFY = "custom_components.vestahome.coordinator.async_verify_connection"
SEND = "custom_components.vestahome.coordinator.async_publish_message"
BLANK = LogicalMessage.blank()
TARGET = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))


class Responses(list):
    """Event-gated replies also wait for HA background command responders."""

    def __init__(self):
        super().__init__()
        self.received = asyncio.Event()

    def append(self, value):
        super().append(value)
        self.received.set()


@pytest.fixture
async def loaded(hass):
    entry = MockConfigEntry(
        domain="vestahome",
        data={"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-private-key"},
        pref_disable_polling=True,
    )
    entry.add_to_hass(hass)
    with patch(VERIFY, return_value=BLANK):
        assert await hass.config_entries.async_setup(entry.entry_id)
    yield entry
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)


def connection(hass, *, admin=True):
    responses = Responses()

    def receive(data):
        responses.append(json.loads(data) if isinstance(data, (str, bytes)) else data)

    user = SimpleNamespace(is_admin=admin, name="Synthetic user", id="synthetic-user")
    client = ActiveConnection(Mock(), hass, receive, user, None, None)
    return client, responses


def request(entry, **changes):
    return {
        "id": 1,
        "type": SEND_COMMAND,
        "entry_id": entry.entry_id,
        "message": TARGET.to_json(),
        **changes,
    }


async def dispatch(hass, client, responses, msg):
    client.async_handle(msg)
    await asyncio.wait_for(responses.received.wait(), 2)
    await hass.async_block_till_done()
    assert len(responses) == 1
    return responses[0]


async def test_setup_registers_once_without_capturing_an_entry(hass):
    assert await async_setup(hass, {})
    original = hass.data["websocket_api"][SEND_COMMAND]
    assert await async_setup(hass, {})
    assert hass.data["websocket_api"][SEND_COMMAND] == original


async def test_admin_acknowledgement_is_not_current_or_echoed_content(hass, loaded):
    client, responses = connection(hass)
    with patch(SEND) as send:
        result = await dispatch(
            hass, client, responses, request(loaded, strategy="row", step_size=2)
        )
    assert result["success"]
    assert result["result"] == {"publish_status": "acknowledged"}
    send.assert_awaited_once_with(
        hass, loaded.runtime_data._draft, TARGET, strategy="row", step_size=2
    )
    assert loaded.runtime_data.data == BLANK
    assert "bits" not in str(result)
    assert "synthetic-private-key" not in str(result)


async def test_non_admin_cannot_publish(hass, loaded):
    client, responses = connection(hass, admin=False)
    with patch(SEND) as send:
        result = await dispatch(hass, client, responses, request(loaded))
    assert result["error"]["code"] == "unauthorized"
    send.assert_not_called()


@pytest.mark.parametrize("message", [None, {}, "{}", "private-invalid-body", "x" * 131073])
async def test_invalid_message_never_dispatches_or_echoes(hass, loaded, message):
    client, responses = connection(hass)
    with patch(SEND) as send:
        result = await dispatch(hass, client, responses, request(loaded, message=message))
    assert result["error"]["code"] == "invalid_message"
    assert "private-invalid-body" not in str(result)
    send.assert_not_called()


@pytest.mark.parametrize(
    "options", [{"step_size": True}, {"strategy": "unknown"}, {"step_size": 2}]
)
async def test_invalid_transition_does_not_disturb_current(hass, loaded, options):
    client, responses = connection(hass)
    with patch(SEND) as send:
        result = await dispatch(hass, client, responses, request(loaded, **options))
    assert result["error"]["code"] == "invalid_transition"
    send.assert_not_called()
    assert loaded.runtime_data.data == BLANK


async def test_flagship_incompatible_logical_value_is_rejected(hass, loaded):
    client, responses = connection(hass)
    heart = LogicalMessage(tuple(("Heart",) * 22 for _ in range(6)))
    with patch(SEND) as send:
        result = await dispatch(hass, client, responses, request(loaded, message=heart.to_json()))
    assert result["error"]["code"] == "invalid_publish_message"
    send.assert_not_called()


@pytest.mark.parametrize("entry_id", [None, "", 7, "x" * 129, "missing-entry"])
async def test_explicit_valid_loaded_target_required(hass, loaded, entry_id):
    client, responses = connection(hass)
    with patch(SEND) as send:
        result = await dispatch(hass, client, responses, request(loaded, entry_id=entry_id))
    assert not result["success"]
    send.assert_not_called()


@pytest.mark.parametrize(
    "failure", [DeliveryUncertain(), InvalidAuth(), RuntimeError("private-upstream")]
)
async def test_failure_is_safe_and_never_retried(hass, loaded, failure):
    client, responses = connection(hass)
    with patch(SEND, side_effect=failure) as send:
        result = await dispatch(hass, client, responses, request(loaded))
    assert not result["success"]
    assert "private-upstream" not in str(result)
    assert send.await_count == 1
    assert loaded.runtime_data.data == BLANK


async def test_unloaded_entry_is_rejected_without_dispatch(hass, loaded):
    assert await hass.config_entries.async_unload(loaded.entry_id)
    client, responses = connection(hass)
    with patch(SEND) as send:
        result = await dispatch(hass, client, responses, request(loaded))
    assert result["error"]["code"] == "board_unavailable"
    send.assert_not_called()


async def test_concurrent_commands_use_existing_busy_gate(hass, loaded):
    client, responses = connection(hass)
    started, release = asyncio.Event(), asyncio.Event()

    async def send(*args, **kwargs):
        started.set()
        await release.wait()

    with patch(SEND, side_effect=send) as post:
        client.async_handle(request(loaded))
        await asyncio.wait_for(started.wait(), 2)
        try:
            client.async_handle(request(loaded, id=2))
            await asyncio.wait_for(responses.received.wait(), 2)
            await hass.async_block_till_done()
            assert responses[0]["error"]["code"] == "operation_busy"
            responses.received.clear()
            release.set()
            await asyncio.wait_for(responses.received.wait(), 2)
            await hass.async_block_till_done()
            assert len(responses) == 2
            assert responses[1]["success"]
            assert post.await_count == 1
        finally:
            release.set()
            await loaded.runtime_data.async_shutdown()


async def test_actual_entry_unload_interrupts_command_without_false_ack(hass, loaded):
    client, responses = connection(hass)
    coordinator = loaded.runtime_data
    started, released = asyncio.Event(), asyncio.Event()

    async def send(*args, **kwargs):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            released.set()

    with patch(SEND, side_effect=send) as post:
        client.async_handle(request(loaded))
        await asyncio.wait_for(started.wait(), 2)
        try:
            assert await hass.config_entries.async_unload(loaded.entry_id)
            await asyncio.wait_for(responses.received.wait(), 2)
            assert released.is_set()
            assert responses[0]["error"]["code"] == "delivery_uncertain"
            assert coordinator.data == BLANK
            assert coordinator.closed
            assert post.await_count == 1
        finally:
            await coordinator.async_shutdown()


async def test_foreign_entry_cannot_be_selected(hass, loaded):
    other = MockConfigEntry(domain="synthetic_other", data={})
    other.add_to_hass(hass)
    client, responses = connection(hass)
    with patch(SEND) as send:
        result = await dispatch(hass, client, responses, request(loaded, entry_id=other.entry_id))
    assert result["error"]["code"] == "board_unavailable"
    send.assert_not_called()
