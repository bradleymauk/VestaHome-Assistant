"""Normal-browser administrator controls; computer tokens cannot approve themselves."""

import probatio
from homeassistant.components import websocket_api

from .connected_computer_control import async_status

COMMAND = "vestahome/computers"


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_computers(hass, connection, message):
    from .library_host import DATA_KEY

    await async_status(hass, connection, message, hass.data.get(DATA_KEY))
