"""Read the existing target coordinator through the ordinary owned carrier."""

from functools import partial

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.library import LibraryError
from .domain.message import LogicalMessage, NoteMessage
from .execution_targets import (
    capture,
    publication_visibility_stamp,
    review_virtual_note_target,
    target_visibility_is_current,
)


async def read(host, access, request, admission, register_check):
    roles = host.authority.store
    role_epoch = roles.execution_epoch

    def authorized():
        if roles is not host.authority.store or roles.execution_epoch != role_epoch:
            raise LibraryError("connected_unauthorized")

    register_check(authorized)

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
        frame, metadata, current = await _virtual_note(host.library, request["target"], recovering)
    else:
        frame, metadata, current = await _coordinator(host, request, admission)
    # Recheck the reviewed target across the final policy read and through handoff.
    current()
    register_check(current)
    await check()
    current()
    return dict(
        format=1,
        collection=request["collection"],
        target=request["target"],
        message=frame.to_data(),
        **metadata,
    )


async def _virtual_note(library, identity, recovering):
    target = review_virtual_note_target(library, identity, presentation=True)
    current = partial(target.check, library, None)
    try:
        if recovering:
            snapshot = await target.owner.snapshot()
            current()
        else:
            snapshot = await target.check_visible(library)
    except OSError, ValueError:
        raise LibraryError("publication_target_unavailable") from None
    if not snapshot["visible"]:
        # The exact terminal original remains available without reopening access to hidden content.
        note = {"revision": snapshot["revision"], "visible": False}
        return NoteMessage.blank(), {"note": note}, current
    note = {
        key: snapshot[key]
        for key in ("revision", "profile", "rotation_transition")
        if key in snapshot
    }
    return NoteMessage.from_data(snapshot["frame"]), {"note": note}, current


async def _coordinator(host, request, admission):
    library = host.library
    if library.shared_settings is None:
        loader = getattr(library, "connected_board_settings", None)
        if loader is None or await loader.load_existing() is None:
            raise LibraryError("shared_settings_unavailable")
    settings, participant = library.shared_settings, library.board_provisioning
    resolve = host.publications.resolve
    if participant is None or resolve is None:
        raise LibraryError("publication_target_unavailable")
    identity = request["target"]

    async def read_profile():
        value = await settings.host.read(admission)
        if value.context[2] != request["collection"]:
            raise LibraryError("connected_library_changed")
        document = value.document()
        row = next((b for b in document.get("boards", ()) if b["board"] == identity), None)
        return document, row

    epoch = settings.host.execution_epoch
    document, profile = await read_profile()
    binding = participant.host.current_bindings()
    product = profile["device_type"] if profile is not None else "Flagship"
    target = capture(library, document, binding, identity, resolve, product=product)
    stamp = publication_visibility_stamp(library, target.native)

    def check_binding():
        if (
            library.shared_settings is not settings
            or library.board_provisioning is not participant
            or library.service.backup_paused
            or settings.host.closed
            or settings.host.paused
            or settings.host.execution_epoch != epoch
            or host.publications.resolve is not resolve
            or not target_visibility_is_current(library, target.native, stamp)
        ):
            raise LibraryError("publication_target_unavailable")
        target.check_current_binding(library, resolve, participant.host.current_bindings(), product)

    def current():
        check_binding()
        expected = NoteMessage if product == "Note" else LogicalMessage
        if (
            not target.coordinator.last_update_success
            or type(target.coordinator.data) is not expected
        ):
            raise LibraryError("publication_target_unavailable")

    check_binding()
    if request["op"] == "target_current":
        await target.coordinator.async_request_refresh()
        admission()
        # Only a concurrent settings edit requires another profile read.
        if settings.host.execution_epoch != epoch:
            epoch = settings.host.execution_epoch
            _, latest = await read_profile()
            if latest != profile:
                raise LibraryError("publication_target_unavailable")
    current()
    return target.coordinator.data, {}, current
