"""Actual HA client decorator dispatch; synthetic users and no installed provider."""

import asyncio

from homeassistant.components import websocket_api

from custom_components.vestahome.gateway_client_host import COMMAND
from custom_components.vestahome.gateway_client_websocket import websocket_gateway_client
from tests_ha.ws_helpers import connection


async def test_client_command_unavailable_without_constructing_provider(hass):
    websocket_api.async_register_command(hass, websocket_gateway_client)
    client, replies = connection(hass)
    client.async_handle({"id": 1, "type": COMMAND, "payload": "{}"})
    await asyncio.wait_for(replies.received.wait(), 2)
    await hass.async_block_till_done()
    assert replies[0]["success"] is False
    assert replies[0]["error"]["code"] == "unavailable"


async def test_client_command_non_admin_rejected(hass):
    websocket_api.async_register_command(hass, websocket_gateway_client)
    client, replies = connection(hass, admin=False)
    client.async_handle({"id": 1, "type": COMMAND, "payload": "{}"})
    await asyncio.wait_for(replies.received.wait(), 2)
    await hass.async_block_till_done()
    assert replies[0]["error"]["code"] == "unauthorized"


async def test_client_command_schema_error_never_echoes_payload(hass):
    websocket_api.async_register_command(hass, websocket_gateway_client)
    client, replies = connection(hass)
    client.async_handle({"id": 1, "type": COMMAND, "payload": {"private-marker": "private-value"}})
    await asyncio.wait_for(replies.received.wait(), 2)
    await hass.async_block_till_done()
    assert replies[0]["error"]["code"] == "invalid_format"
    assert "private-marker" not in str(replies)
    assert "private-value" not in str(replies)
