"""Dedicated client command; provider remains explicitly absent by default."""

import probatio
from homeassistant.components import websocket_api

from .gateway_client_host import COMMAND, async_client
from .gateway_ha import async_bind_principal


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_gateway_client(hass, connection, message):
    """Keep submitted/private inner values out of schema and exception diagnostics."""
    await async_client(hass, connection, message, bind=async_bind_principal)
