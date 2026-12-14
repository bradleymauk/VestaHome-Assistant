"""Read the existing target coordinator through the ordinary owned carrier."""

import json
from functools import partial

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.library import LibraryError
from .domain.message import LogicalMessage, NoteMessage
from .execution_targets import (
    capture,
    publication_visibility_stamp,
    publication_visible,
    review_virtual_note_target,
    target_visibility_is_current,
)


async def read(host, access, request, admission, register_check):
    async def check():
        admission()
        policy = await host._call(
            partial(host.repository.query, access, {"op": "policy"}), read=True
        )
        admission()
        if policy["collection"] != request["collection"]:
            raise LibraryError("connected_library_changed")

    await check()
    if request["target"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
        recovering = "operation" in request and await host.publications.has_recovery_binding(
            access, request
        )
        content = await _virtual_note(
            host.library, request["target"], register_check, recovering=recovering
        )
    else:
        content = await _coordinator(host, access, request, admission, register_check)
    await check()
    return dict(format=1, collection=request["collection"], target=request["target"], **content)


async def _virtual_note(library, identity, register_check, *, recovering=False):
    target = review_virtual_note_target(library, identity, presentation=True)
    register_check(partial(target.check, library, None))
    try:
        if recovering:
            snapshot = await target.owner.snapshot()
            target.check(library, None)
        else:
            snapshot = await target.check_visible(library)
    except OSError, ValueError:
        raise LibraryError("publication_target_unavailable") from None
    if not snapshot["visible"]:
        # The exact terminal original remains available without reopening access to hidden content.
        return {
            "message": NoteMessage.blank().to_data(),
            "note": {"revision": snapshot["revision"], "favorite": False, "visible": False},
        }
    return {
        "message": snapshot["frame"],
        "note": {
            key: snapshot[key]
            for key in ("revision", "favorite", "profile", "rotation_transition")
            if key in snapshot
        },
    }


async def _coordinator(host, access, request, admission, register_check):
    from .connected_targets import read as catalog

    before = await catalog(host, access, request, admission, include_note=True)
    row = next((row for row in before["targets"] if row["id"] == request["target"]), None)
    if row is None or not row.get("visible", True):
        raise LibraryError("publication_target_unavailable")
    library = host.library
    settings, participant = library.shared_settings, library.board_provisioning
    epoch = settings.host.execution_epoch
    value = await settings.host.read(admission)
    binding = participant.host.current_bindings()
    resolve = host.publications.resolve
    product = row.get("product", "Flagship")
    target = capture(
        library, value.document(), binding, request["target"], resolve, product=product
    )
    stamp = publication_visibility_stamp(library, target.native)
    if not publication_visible(library, target.native):
        raise LibraryError("publication_target_unavailable")

    def current():
        target.check(library, resolve)
        if (
            library.shared_settings is not settings
            or library.board_provisioning is not participant
            or settings.host.execution_epoch != epoch
            or participant.host.current_bindings() is not binding
            or host.publications.resolve is not resolve
            or not target.coordinator.last_update_success
            or not target_visibility_is_current(library, target.native, stamp)
            or type(target.coordinator.data)
            is not (NoteMessage if product == "Note" else LogicalMessage)
        ):
            raise LibraryError("publication_target_unavailable")

    if request["op"] == "target_current":
        await target.coordinator.async_request_refresh()
    after = await catalog(host, access, request, admission, include_note=True)
    current()
    register_check(current)
    if before != after:
        raise LibraryError("publication_target_unavailable")
    return {"message": json.loads(target.coordinator.data.to_json())}
