"""Common connected target discovery; execution adapters remain HA responsibilities."""

import json
from functools import partial

from .connected_target_presentation import display_name
from .connected_target_presentation import row as presentation_row
from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NOTE_NAME,
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
)
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError
from .execution_targets import publication_visible
from .target_roster import capture_roster, resolve_coordinator


async def read(host, access, request, admission):
    """Read portable display metadata without creating profiles, bindings or jobs.

    Catalog presence identifies a target; it is neither a write grant nor proof
    of publication/scheduler readiness. All actions retain their existing live
    preflight and original-result checks.
    """
    library = host.library
    admission()
    await host._call(access.check)
    policy = await host._call(partial(host.repository.query, access, {"op": "policy"}))
    if policy["collection"] != request["collection"]:
        raise LibraryError("connected_library_changed")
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
    for identity in sorted(binding.available):
        profile = physical.get(identity)
        if profile is None:
            continue
        product = profile["device_type"]
        if product != "Flagship" and format_number != 2:
            continue
        native = roster.native(identity)
        coordinator = resolve_coordinator(resolve, native, product)
        if coordinator is None:
            continue
        targets.append(
            dict(
                id=identity,
                name=display_name(snapshot, native, profile["name"]),
                special_bit=profile["special_bit"],
                **({"product": "Note"} if product == "Note" else {}),
                **(presentation_row(snapshot, native, "physical") if snapshot is not None else {}),
                **(
                    {"visible": False}
                    if format_number == 2 and not publication_visible(library, native)
                    else {}
                ),
            )
        )
        captured.append((native, product, coordinator))
    virtual = roster.virtual
    if virtual is not None:
        targets.append(
            dict(
                id=virtual.identity,
                name=display_name(snapshot, virtual.native, virtual.name),
                special_bit=virtual.special_bit,
                **(
                    presentation_row(snapshot, virtual.native, "playground")
                    if snapshot is not None
                    else {}
                ),
                **(
                    {"visible": False}
                    if format_number == 2 and not publication_visible(library, virtual.native)
                    else {}
                ),
            )
        )
    note = getattr(library, "note_playground", None) if format_number == 2 else None
    note_presentation = await note.target_presentation() if note is not None else None
    note_epoch = None
    if note_presentation is not None:
        identity = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        note_epoch, visible, appearance = note_presentation
        targets.append(
            dict(
                id=identity,
                name=display_name(snapshot, NOTE_HISTORY_TARGET, ASSISTANT_PLAYGROUND_NOTE_NAME),
                product="Note",
                special_bit="Heart",
                **(
                    presentation_row(snapshot, NOTE_HISTORY_TARGET, "playground")
                    | {"appearance": appearance}
                ),
                visible=visible,
            )
        )
    if len(targets) > 256:
        raise LibraryError("publication_capacity")
    await host._call(access.check)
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
        or format_number == 2
        and getattr(library, "note_playground", None) is not note
        or note is not None
        and note_presentation is not None
        and note.target_presentation_epoch != note_epoch
        or any(
            resolve_coordinator(resolve, native, product) is not coordinator
            for native, product, coordinator in captured
        )
        or not roster.current(library)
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
