"""The existing context-fenced native publish bridge for the selected script.

Only a trusted HA context descended from our selected action admits this bridge.
It does not widen ordinary computer-token permissions or accept browser-supplied
actor/context fields. Native admission and target arbitration still decide sends.
"""

import json

from .domain.message import LogicalMessage, NoteMessage
from .native_publication import publish_native_frame
from .publication_author import ASSISTANT_ACTOR
from .publish_action_dispatch import ACTION_ORIGIN
from .publish_action_settings import PublishActionError


async def publish_from_action(hass, owner, call):
    from .websocket import _loaded_board

    if (
        owner.dispatcher.closed
        or not owner.dispatcher.originated(call.context)
        or set(call.data)
        not in ({"entry_id", "message", "operation"}, {"entry_id", "operation", "original_only"})
    ):
        raise PublishActionError("unauthorized")
    board = _loaded_board(hass, call.data["entry_id"])
    if board is None or getattr(board[1], "virtual", False):
        raise PublishActionError("publish_action_board_unavailable")
    entry, coordinator = board
    product = getattr(coordinator, "product", "Flagship")
    if "original_only" in call.data:
        from .board_settings_host import board_visible
        from .native_publication import capture_native_publication_context, is_current_target
        from .native_publication_original import lookup

        installation, _, current = capture_native_publication_context(hass)
        if call.data["original_only"] is not True or not board_visible(hass, entry.entry_id):
            raise PublishActionError("unauthorized")
        state = await lookup(
            installation.service,
            call.data["operation"],
            ASSISTANT_ACTOR,
            entry.entry_id,
            product,
            False,
        )
        current()
        if (
            owner.dispatcher.closed
            or not owner.dispatcher.originated(call.context)
            or not board_visible(hass, entry.entry_id)
            or not is_current_target(
                lambda: _loaded_board(hass, entry.entry_id), entry, coordinator, product
            )
            or state != "published"
        ):
            raise PublishActionError("publication_not_confirmed")
        return
    payload = call.data["message"]
    if type(payload) is dict:
        payload = json.dumps(payload, allow_nan=False)
    codec = NoteMessage if product == "Note" else LogicalMessage
    message = codec.from_json(payload)
    from .publication_events import operation

    with operation(coordinator):
        return await _publish_validated_action(
            hass, owner, call, entry, coordinator, product, message
        )


async def _publish_validated_action(hass, owner, call, entry, coordinator, product, message):
    from .activity import CONTEXT
    from .websocket import _loaded_board

    def authorize():
        if owner.dispatcher.closed or not owner.dispatcher.originated(call.context):
            raise PublishActionError("unauthorized")

    origin = ACTION_ORIGIN.set(True)
    activity_context = CONTEXT.set(call.context)
    try:
        return await publish_native_frame(
            hass,
            entry.entry_id,
            entry,
            coordinator,
            message,
            product=product,
            lookup=lambda: _loaded_board(hass, entry.entry_id),
            authorize=authorize,
            actor=ASSISTANT_ACTOR,
            operation=call.data["operation"],
        )
    finally:
        CONTEXT.reset(activity_context)
        ACTION_ORIGIN.reset(origin)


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
