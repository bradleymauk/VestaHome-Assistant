"""Common connected target discovery; execution adapters remain HA responsibilities."""

import json
from functools import partial

from .connected_target_presentation import display_name
from .connected_target_presentation import row as presentation_row
from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NOTE_NAME,
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    assistant_playground_identity,
)
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError
from .execution_targets import publication_visible
from .room_catalog import room_catalog


async def read(host, access, request, admission, *, include_note=False):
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
    for identity in sorted(binding.available):
        profile = physical.get(identity)
        if profile is None:
            continue
        product = profile["device_type"]
        if product != "Flagship" and format_number != 2 and not include_note:
            continue
        native = binding.native[identity]
        coordinator = resolve(native)
        if (
            coordinator is None
            or coordinator.closed
            or getattr(coordinator, "virtual", False)
            or getattr(coordinator, "product", "Flagship") != product
        ):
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
        captured.append((native, coordinator))
    provider = getattr(library, "assistant_playground", None)
    virtual = provider() if provider is not None else None
    if virtual is not None:
        if (
            virtual.identity != assistant_playground_identity(value.context[0])
            or virtual.identity in physical
            or virtual.native in binding.native.values()
        ):
            raise LibraryError("publication_target_unavailable")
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
    note_epoch, area, room = None, None, None
    if note_presentation is not None:
        identity = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        if identity in physical or any(row["id"] == identity for row in targets):
            raise LibraryError("publication_target_unavailable")
        note_epoch, visible, profile = note_presentation
        area = profile.get("area_id")
        room = _note_room(library, request["collection"], area)
        targets.append(
            dict(
                id=identity,
                name=display_name(snapshot, NOTE_HISTORY_TARGET, ASSISTANT_PLAYGROUND_NOTE_NAME),
                product="Note",
                special_bit="Heart",
                kind="playground",
                location=room["name"] if room else "",
                appearance=profile.get("appearance", "Black"),
                visible=visible,
                **({"location_icon": room["icon"]} if room and room["icon"] else {}),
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
        and (
            note.target_presentation_epoch != note_epoch
            or getattr(note, "native_area", None) is not None
            and note.native_area() != area
            or _note_room(library, request["collection"], area) != room
        )
        or any(
            resolve(native) is not coordinator or coordinator.closed
            for native, coordinator in captured
        )
        or getattr(library, "assistant_playground", None) is not provider
        or provider is not None
        and provider() != virtual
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


def _note_room(library, collection, area):
    loader = getattr(library, "connected_board_settings", None)
    rooms = room_catalog(loader.rooms(), collection)["rooms"] if loader and area else ()
    return next((row for row in rooms if row["id"] == area), None)
