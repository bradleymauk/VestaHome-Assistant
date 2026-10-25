"""Actual HA decorator/dispatch lane, memory-only; live principal tested separately."""

import asyncio
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.components import websocket_api

from custom_components.vestahome.gateway_connection import COMMAND, descriptor
from custom_components.vestahome.gateway_connection_host import begin_setup, finish_setup
from custom_components.vestahome.gateway_connection_websocket import websocket_connection_check
from tests_ha.ws_helpers import connection


async def test_admin_dispatch_awaits_handler_and_returns_only_constant_descriptor(hass):
    state = begin_setup(hass)
    finish_setup(hass, state)
    websocket_api.async_register_command(hass, websocket_connection_check)
    client, responses = connection(hass)
    principal = Mock()
    with patch(
        "custom_components.vestahome.gateway_connection_websocket.async_bind_principal",
        new=AsyncMock(return_value=principal),
    ) as bind:
        client.async_handle({"id": 1, "type": COMMAND, "version": 1})
        await asyncio.wait_for(responses.received.wait(), 2)
        await hass.async_block_till_done()
    assert responses == [{"id": 1, "type": "result", "success": True, "result": descriptor()}]
    bind.assert_awaited_once()
    principal.check_owner.assert_called_once_with(state)
    principal.close.assert_called_once()


async def test_non_admin_dispatch_is_denied_before_principal_binding(hass):
    websocket_api.async_register_command(hass, websocket_connection_check)
    client, responses = connection(hass, admin=False)
    with patch(
        "custom_components.vestahome.gateway_connection_websocket.async_bind_principal",
        new=AsyncMock(),
    ) as bind:
        client.async_handle({"id": 1, "type": COMMAND, "version": 1})
        await asyncio.wait_for(responses.received.wait(), 2)
        await hass.async_block_till_done()
    assert responses[0]["success"] is False
    assert responses[0]["error"]["code"] == "unauthorized"
    bind.assert_not_awaited()
