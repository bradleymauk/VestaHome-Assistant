"""Explicit adoption control; no UI, initialization, gateway provider or replay."""

import probatio
from homeassistant.components import websocket_api

from .gateway_ha import async_bind_reviewer
from .library_adoption_control import COMMAND, async_control, retire_adoption


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_adoption_control(hass, connection, message):
    await async_control(hass, connection, message, bind=async_bind_reviewer)


def setup_adoption_control(hass):
    """Domain reload retires enablement; board-entry reload never owns this store."""
    retire_adoption(hass)
    websocket_api.async_register_command(hass, websocket_adoption_control)
