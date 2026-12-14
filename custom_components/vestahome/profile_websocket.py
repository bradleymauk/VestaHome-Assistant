"""Read-only Assistant display identity for authenticated administrators."""

import probatio
from homeassistant.components import websocket_api

from .library_host import DATA_KEY
from .publication_author import ASSISTANT_NAME

COMMAND = "vestahome/profile"


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_profile(hass, connection, msg):
    owner, user = hass.data.get(DATA_KEY), connection.user
    if (
        set(msg) != {"id", "type", "action"}
        or msg.get("action") != "read"
        or owner is None
        or owner.service.state in ("closing", "closed")
        or user is None
        or not user.is_admin
        or type(getattr(user, "id", None)) is not str
        or not 1 <= len(user.id) <= 128
    ):
        connection.send_error(
            msg["id"], "profile_unavailable", "Your name could not be loaded or saved."
        )
        return
    connection.send_result(msg["id"], {"name": ASSISTANT_NAME})
