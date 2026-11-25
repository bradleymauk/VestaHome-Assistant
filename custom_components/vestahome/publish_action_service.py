"""The existing context-fenced native publish bridge for the selected script.

Only a trusted HA context descended from our selected action admits this bridge.
It does not widen ordinary computer-token permissions or accept browser-supplied
actor/context fields. Native admission and target arbitration still decide sends.
"""

import json
from functools import partial

from .attribution_store import PUBLICATION_ACTOR
from .domain.message import LogicalMessage
from .publication_author import ASSISTANT_ACTOR
from .publication_scope import PUBLICATION_SCOPE, PublicationScope
from .publish_action_dispatch import ACTION_ORIGIN
from .publish_action_settings import PublishActionError


async def publish_from_action(hass, owner, call):
    from .websocket import _loaded_board

    if (
        owner.dispatcher.closed
        or not owner.dispatcher.originated(call.context)
        or set(call.data) != {"entry_id", "message"}
    ):
        raise PublishActionError("unauthorized")
    board = _loaded_board(hass, call.data["entry_id"])
    if board is None or getattr(board[1], "virtual", False):
        raise PublishActionError("publish_action_board_unavailable")
    entry, coordinator = board
    payload = call.data["message"]
    if type(payload) is dict:
        payload = json.dumps(payload, allow_nan=False)
    message = LogicalMessage.from_json(payload)
    from .publication_events import operation

    with operation(coordinator):
        return await _publish_validated_action(hass, owner, call, entry, coordinator, message)


async def _publish_validated_action(hass, owner, call, entry, coordinator, message):
    from .library_host import DATA_KEY
    from .websocket import _loaded_board

    library = hass.data.get(DATA_KEY)
    policy = None
    if library is not None and library.scheduler is not None:
        policy = await library.scheduler.publication_guard(entry.entry_id, override=False)
    access = None
    if library is not None and library.connected_rotations is not None:
        from .connected_library_authority import ServerActor

        access = await library.connected_library._call(
            partial(
                library.connected_library.authority.capture,
                ServerActor(None, ASSISTANT_ACTOR, ASSISTANT_ACTOR, True),
            )
        )

    def admission():
        if (
            owner.dispatcher.closed
            or not owner.dispatcher.originated(call.context)
            or _loaded_board(hass, entry.entry_id) != (entry, coordinator)
        ):
            raise PublishActionError("unauthorized")
        if policy is not None:
            policy()

    actor = PUBLICATION_ACTOR.set(ASSISTANT_ACTOR)
    scope = PUBLICATION_SCOPE.set(PublicationScope(access) if access is not None else None)
    origin = ACTION_ORIGIN.set(True)
    from .activity import CONTEXT

    activity_context = CONTEXT.set(call.context)
    try:
        await coordinator.async_publish(message, admission=admission)
    finally:
        CONTEXT.reset(activity_context)
        ACTION_ORIGIN.reset(origin)
        PUBLICATION_SCOPE.reset(scope)
        PUBLICATION_ACTOR.reset(actor)


def setup_action_publication(hass, owner):
    from homeassistant.exceptions import HomeAssistantError

    async def publish(call):
        try:
            await publish_from_action(hass, owner, call)
        except Exception:
            raise HomeAssistantError(
                "Action-originated board publication was not confirmed; do not retry automatically."
            ) from None

    hass.services.async_register("vestahome", "publish_from_action", publish)
