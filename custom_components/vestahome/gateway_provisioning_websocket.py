"""First-use backend adapter, separate from review UI and runtime activation."""

import probatio
from homeassistant.components import websocket_api

from .gateway_ha import async_bind_reviewer
from .gateway_provisioning_control import COMMAND, async_provision


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_gateway_provision(hass, connection, message):
    await async_provision(hass, connection, message, bind=async_bind_reviewer)
