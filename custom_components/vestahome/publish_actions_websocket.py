"""Existing Assistant-settings authorization, strict per-target action selection."""

import probatio
from homeassistant.components import websocket_api

from .publish_action_settings import PublishActionError
from .publish_actions_host import KEY

COMMAND = "vestahome/publish_actions"


@websocket_api.websocket_command({probatio.Required("type"): COMMAND, str: object})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_publish_actions(hass, connection, msg):
    user = connection.user

    def admission():
        if user is None or connection.user is not user or not user.is_admin:
            raise PublishActionError("unauthorized")
        if hass.data.get(KEY) is not owner or owner.dispatcher.closed:
            raise PublishActionError("publish_actions_closed")

    owner = hass.data.get(KEY)
    try:
        if owner is None:
            raise PublishActionError("publish_actions_unavailable")
        admission()
        action = msg.get("action")
        fields = {"id", "type", "action"}
        if action == "save":
            fields |= {"entry_id", "baseline", "selection"}
        if action not in ("read", "save") or set(msg) != fields:
            raise PublishActionError("invalid_publish_action")
        result = (
            owner.snapshot()
            if action == "read"
            else owner.save(msg["entry_id"], msg["baseline"], msg["selection"], admission)
        )
        admission()
        connection.send_result(msg["id"], result)
    except PublishActionError, TypeError, KeyError, ValueError:
        connection.send_error(
            msg["id"],
            "publish_actions_unavailable",
            "Publish action settings were not confirmed. Refresh before saving again.",
        )
