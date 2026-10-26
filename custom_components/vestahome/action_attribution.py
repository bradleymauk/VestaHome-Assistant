"""Legacy native-configuration annotations; Library/History use atomic participants."""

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
