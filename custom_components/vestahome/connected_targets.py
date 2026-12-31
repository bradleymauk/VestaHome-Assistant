"""Common connected target discovery; execution adapters remain HA responsibilities."""

import json
from functools import partial

from .connected_target_presentation import portable_row
from .connected_target_presentation import row as presentation_row
from .domain.library import LibraryError
from .execution_targets import publication_visible
from .target_roster import capture_roster


async def read(host, access, request, admission):
    """Read portable display metadata without creating profiles, bindings or jobs.

    Catalog presence identifies a target; it is neither a write grant nor proof
    of publication/scheduler readiness. All actions retain their existing live
    preflight and original-result checks.
    """
    library = host.library
    admission()
    verify = partial(host.repository.require_collection, access, request["collection"])
    await host._call(verify)
    if library.shared_settings is None:
        loader = getattr(library, "connected_board_settings", None)
        if loader is None or await loader.load_existing() is None:
            raise LibraryError("shared_settings_unavailable")
    settings, participant = library.shared_settings, library.board_provisioning
    if participant is None:
        raise LibraryError("publication_target_unavailable")
    epoch = settings.host.execution_epoch
    value = await settings.host.read(admission)
    if value.context[2] != request["collection"]:
        raise LibraryError("connected_library_changed")
    binding = participant.host.current_bindings()
    resolve = host.publications.resolve
    if resolve is None:
        raise LibraryError("publication_target_unavailable")
    format_number = request.get("format", 1)
    presentation = getattr(library, "target_presentation", None) if format_number == 2 else None
    if format_number == 2 and presentation is None:
        raise LibraryError("shared_settings_unavailable")
    snapshot = presentation() if presentation is not None else None
    targets, captured = [], []
    physical = {row["board"]: row for row in value.document().get("boards", ())}
    roster = capture_roster(library, binding, coordinator=value.context[0], profiles=physical)
    store_review = None
    for target in roster.targets.values():
        if target.product is None or format_number == 1 and target.product != "Flagship":
            continue
        if not target.virtual:
            coordinator = target.coordinator(resolve)
            if coordinator is None:
                continue
            captured.append((target, coordinator))
        row = portable_row(snapshot, target)
        if format_number == 2:
            if target.store is not None:
                review = await target.store.target_presentation()
                if review is None:
                    continue
                revision, row["visible"], row["appearance"] = review
                store_review = target.store, revision
            elif not publication_visible(library, target.native):
                row["visible"] = False
            kind = "playground" if target.virtual else "physical"
            row = presentation_row(snapshot, target.native, kind) | row
        targets.append(row)
    if len(targets) > 256:
        raise LibraryError("publication_capacity")
    await host._call(verify)
    admission()
    if (
        library.connected_library is not host
        or library._stop_task is not None
        or library.service.backup_paused
        or library.shared_settings is not settings
        or settings.host.closed
        or settings.host.paused
        or settings.host.execution_epoch != epoch
        or library.board_provisioning is not participant
        or participant.host.current_bindings() is not binding
        or host.publications.resolve is not resolve
        or store_review is not None
        and store_review[0].target_presentation_epoch != store_review[1]
        or any(target.coordinator(resolve) is not owner for target, owner in captured)
        or not roster.current(library, include_store=format_number == 2)
        or presentation is not None
        and (
            getattr(library, "target_presentation", None) is not presentation
            or presentation() != snapshot
        )
    ):
        raise LibraryError("publication_target_unavailable")
    result = dict(
        format=format_number,
        collection=request["collection"],
        targets=sorted(targets, key=lambda row: row["id"]),
    )
    if format_number == 2 and len(json.dumps(result, ensure_ascii=False).encode()) > 262144:
        raise LibraryError("publication_capacity")
    return result
