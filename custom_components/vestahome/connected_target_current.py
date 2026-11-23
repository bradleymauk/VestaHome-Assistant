"""Read the existing target coordinator through the ordinary owned carrier."""

import json

from .domain.library import LibraryError
from .domain.message import LogicalMessage
from .execution_targets import capture


async def read(host, access, request, admission):
    from .connected_targets import read as catalog

    before = await catalog(host, access, request, admission)
    if request["target"] not in {row["id"] for row in before["targets"]}:
        raise LibraryError("publication_target_unavailable")
    library = host.library
    settings, participant = library.shared_settings, library.board_provisioning
    epoch = settings.host.execution_epoch
    value = await settings.host.read(admission)
    binding = participant.host.current_bindings()
    resolve = host.publications.resolve
    target = capture(library, value.document(), binding, request["target"], resolve)
    if request["op"] == "target_current":
        await target.coordinator.async_request_refresh()
    after = await catalog(host, access, request, admission)
    target.check(library, resolve)
    if (
        before != after
        or library.shared_settings is not settings
        or library.board_provisioning is not participant
        or settings.host.execution_epoch != epoch
        or participant.host.current_bindings() is not binding
        or host.publications.resolve is not resolve
        or not target.coordinator.last_update_success
        or type(target.coordinator.data) is not LogicalMessage
    ):
        raise LibraryError("publication_target_unavailable")
    return dict(
        format=1,
        collection=request["collection"],
        target=request["target"],
        message=json.loads(target.coordinator.data.to_json()),
    )
