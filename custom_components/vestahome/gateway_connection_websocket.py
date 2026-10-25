"""HA callback adapter for the constant authenticated connection descriptor."""

import probatio
from homeassistant.components import websocket_api

from .gateway_connection import COMMAND
from .gateway_connection_host import async_check
from .gateway_ha import async_bind_principal


@websocket_api.websocket_command(
    {probatio.Required("type"): COMMAND, probatio.Required("version"): int}
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_connection_check(hass, connection, message):
    """Never exposes content, pairing metadata or request-controlled authority."""
    await async_check(hass, connection, message, bind=async_bind_principal)
