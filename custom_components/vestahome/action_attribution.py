"""Attach server-authenticated actors to confirmed user actions only."""

import json
import logging

_LOGGER = logging.getLogger(__name__)


async def record_action(owner, user, action, subject):
    """Separate metadata commit; never replay content after metadata failure."""
    profiles = getattr(owner, "profiles", None)
    actor = getattr(user, "id", None)
    if profiles is not None and type(actor) is str:
        try:
            await owner.service._call(profiles.record, actor, action, subject)
        except Exception:
            # Content/device outcome has already committed. Never turn a missing
            # annotation into a failed/uncertain publish or invite a second send.
            owner.profile_error = "profile_unavailable"
            _LOGGER.error("Action attribution was not retained; the content outcome is unchanged.")


async def record_library(owner, user, payload, result):
    """A reservation/read is not an edit. Receipt revision keeps retries idempotent."""
    if getattr(owner, "profiles", None) is None:
        return
    request, reply = json.loads(payload), json.loads(result)
    if request.get("op") != "execute" or reply.get("status") != "committed":
        return
    for reference in reply.get("references", []):
        await record_action(
            owner, user, request["command"], reference["id"] + ":" + reference["revision"]
        )


async def record_schedule(owner, user, request, result):
    """Record schedule definitions/actions, never autonomous clock observations."""
    if getattr(owner, "profiles", None) is None or request["op"] not in (
        "create",
        "edit",
        "delete",
        "publish_now",
    ):
        return
    reply = json.loads(result)
    subject = request.get("id")
    if type(subject) is str:
        await record_action(
            owner,
            user,
            "schedule_" + request["op"],
            subject + ":" + str(reply.get("generation", "")),
        )


async def record_board_edit(owner, user, request, result):
    """Compare the validated full-editor baseline; unchanged boards get no author."""
    if getattr(owner, "profiles", None) is None:
        return
    before = {row["entry_id"]: row for row in request["native_before"]}
    after = {row["entry_id"]: row for row in request["native_after"]}
    for identity, row in after.items():
        if before.get(identity) != row:
            await record_action(owner, user, "edit_board", identity + ":" + result["revision"])
    for identity in before.keys() - after.keys():
        await record_action(owner, user, "delete_board", identity + ":" + result["revision"])
