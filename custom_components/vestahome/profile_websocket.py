"""Authenticated own-profile settings; no browser-supplied actor identities."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .library_host import DATA_KEY
from .library_websocket import _RequestLease

COMMAND = "vestahome/profile"
LEASE = "vestahome_profile_request"


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_profile(hass, connection, msg):
    """Retain admitted worker work after disconnect, suppress private late replies."""
    owner, user = hass.data.get(DATA_KEY), connection.user
    action = msg.get("action")
    expected = {"id", "type", "action"} | ({"name"} if action == "save" else set())
    if (
        set(msg) != expected
        or action not in ("read", "save")
        or owner is None
        or getattr(owner, "profiles", None) is None
        or LEASE in connection.subscriptions
        or user is None
        or not user.is_admin
        or type(getattr(user, "id", None)) is not str
        or (action == "save" and (type(msg.get("name")) is not str or len(msg["name"]) > 200))
    ):
        connection.send_error(
            msg["id"], "profile_unavailable", "Your name could not be loaded or saved."
        )
        return
    lease = _RequestLease()
    connection.subscriptions[LEASE] = lease
    result, failure = None, "profile_unavailable"
    try:
        try:
            result = await owner.service._call(
                owner.profiles.request, user.id, action, msg.get("name")
            )
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
        except Exception as error:
            if getattr(error, "code", None) == "library_busy":
                failure = "profile_busy"
        if not lease.active:
            return
        if connection.user is not user or not user.is_admin or hass.data.get(DATA_KEY) is not owner:
            return
        if result is None or owner.service.state in ("closing", "closed"):
            connection.send_error(msg["id"], failure, "Your name could not be loaded or saved.")
        else:
            connection.send_result(msg["id"], result)
    finally:
        if connection.subscriptions.get(LEASE) is lease:
            connection.subscriptions.pop(LEASE)
        lease()
