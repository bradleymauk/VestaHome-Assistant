"""Role-bound target settings on the connected Library carrier."""

from functools import partial

from .connected_settings_policy import SettingsFence
from .domain.connected_access import Resource, evaluate
from .domain.library import LibraryError
from .gateway_approvals import ApprovalError


async def request(host, access, command, admission, fence, register_check):
    if command.get("product") == "Note":
        return await _virtual_note(host, access, command, admission, fence, register_check)
    settings = getattr(host.library, "connected_board_settings", None)
    if settings is None:
        raise LibraryError("shared_settings_unavailable")
    return await settings.request(access, command, admission, fence, register_check)


async def _virtual_note(host, access, command, admission, fence, register_check):
    library = host.library
    owner = getattr(library, "note_playground", None)
    if owner is None:
        raise LibraryError("publication_target_unavailable")
    update = command["op"] == "board_settings_update"
    can_manage = (
        evaluate(access.principal, "ManageDevices", Resource("SharedSettings")) == "Allowed"
    )
    if update and not can_manage:
        raise LibraryError("connected_unauthorized")

    def check_owner():
        if getattr(library, "note_playground", None) is not owner:
            raise LibraryError("publication_target_unavailable")
        if update and library.service.backup_paused:
            raise LibraryError("library_busy")

    register_check(check_owner)

    async def check():
        admission()
        policy = await host._call(partial(host.repository.query, access, {"op": "policy"}))
        admission()
        if policy["collection"] != command["collection"]:
            raise LibraryError("connected_library_changed")

    settings_fence = SettingsFence(access, fence)

    def before_commit():
        try:
            settings_fence.claim()
        except ApprovalError:
            raise LibraryError("connected_unauthorized") from None

    try:
        check_owner()
        result = await owner.publication(
            command, access.actor.digest.hex(), check, before_commit=before_commit
        )
        if not update and result["receipt"] is None and not can_manage:
            raise LibraryError("connected_unauthorized")
        return result
    except LibraryError:
        raise
    except OSError, ValueError:
        raise LibraryError("publication_target_unavailable") from None
