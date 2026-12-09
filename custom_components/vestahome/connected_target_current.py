"""Read the existing target coordinator through the ordinary owned carrier."""

import json

from .domain.library import LibraryError
from .domain.message import LogicalMessage, NoteMessage
from .execution_targets import capture, publication_visibility_stamp, publication_visible


async def read(host, access, request, admission):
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
    if request["op"] == "target_current":
        await target.coordinator.async_request_refresh()
    after = await catalog(host, access, request, admission, include_note=True)
    target.check(library, resolve)
    if (
        before != after
        or library.shared_settings is not settings
        or library.board_provisioning is not participant
        or settings.host.execution_epoch != epoch
        or participant.host.current_bindings() is not binding
        or host.publications.resolve is not resolve
        or not target.coordinator.last_update_success
        or not publication_visible(library, target.native)
        or stamp != publication_visibility_stamp(library, target.native)
        or type(target.coordinator.data)
        is not (NoteMessage if product == "Note" else LogicalMessage)
    ):
        raise LibraryError("publication_target_unavailable")
    return dict(
        format=1,
        collection=request["collection"],
        target=request["target"],
        message=json.loads(target.coordinator.data.to_json()),
    )
