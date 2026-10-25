"""Admin management command; no production pairing provider is installed here."""

import probatio
from homeassistant.components import websocket_api
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback

from .gateway_client_websocket import websocket_gateway_client
from .gateway_ha import async_bind_reviewer
from .gateway_management_host import COMMAND, async_manage, retire_management

_STOP_KEY = "vestahome_gateway_management_stop"


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_gateway_management(hass, connection, message):
    """Manual exact-field validation keeps private input out of schema errors."""
    await async_manage(hass, connection, message, bind=async_bind_reviewer)


def setup_gateway_management(hass):
    """Register gated management/client adapters with one loop-owned stop observer."""
    retire_management(hass)
    previous = hass.data.pop(_STOP_KEY, None)
    if previous is not None:
        previous()

    @callback
    def stop(_event):
        hass.data.pop(_STOP_KEY, None)
        retire_management(hass)

    hass.data[_STOP_KEY] = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop)
    websocket_api.async_register_command(hass, websocket_gateway_management)
    websocket_api.async_register_command(hass, websocket_gateway_client)
