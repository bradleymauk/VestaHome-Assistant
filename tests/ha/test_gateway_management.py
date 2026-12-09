"""Actual HA management decorator/dispatch, memory-only; not a live installation."""

import asyncio

from homeassistant.components import websocket_api

from custom_components.vestahome.gateway_management_host import COMMAND
from custom_components.vestahome.gateway_management_websocket import websocket_gateway_management
from tests.ha.ws_helpers import connection


async def test_default_management_is_unavailable_without_constructing_a_provider(hass):
    websocket_api.async_register_command(hass, websocket_gateway_management)
    client, replies = connection(hass)
    client.async_handle({"id": 1, "type": COMMAND, "action": "status"})
    await asyncio.wait_for(replies.received.wait(), 2)
    await hass.async_block_till_done()
    assert replies == [
        {
            "id": 1,
            "type": "result",
            "success": True,
            "result": {"state": "unavailable", "pending": None},
        }
    ]


async def test_non_admin_cannot_dispatch_management(hass):
    websocket_api.async_register_command(hass, websocket_gateway_management)
    client, replies = connection(hass, admin=False)
    client.async_handle({"id": 1, "type": COMMAND, "action": "status"})
    await asyncio.wait_for(replies.received.wait(), 2)
    await hass.async_block_till_done()
    assert replies[0]["success"] is False
    assert replies[0]["error"]["code"] == "unauthorized"


async def test_checkpoint_fields_cannot_supply_a_trusted_digest(hass):
    websocket_api.async_register_command(hass, websocket_gateway_management)
    client, replies = connection(hass)
    client.async_handle(
        {
            "id": 1,
            "type": COMMAND,
            "action": "checkpoint-review",
            "operation": "activate",
            "digest": "private-marker",
        }
    )
    await asyncio.wait_for(replies.received.wait(), 2)
    await hass.async_block_till_done()
    assert replies[0]["error"]["code"] == "invalid_format"
    assert "private-marker" not in str(replies)
