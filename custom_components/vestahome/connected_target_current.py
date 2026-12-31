"""Own Current admission and handoff for every connected target."""

from functools import partial

from .domain.library import LibraryError
from .domain.message import LogicalMessage, NoteMessage
from .execution_targets import TargetPurpose, VirtualNoteExecutionTarget, capture_target


async def read(host, access, request, admission, register_check):
    library = host.library
    service = library.service
    roles = host.authority.store
    role_epoch = roles.execution_epoch

    def authorized():
        if roles is not host.authority.store or roles.execution_epoch != role_epoch:
            raise LibraryError("connected_unauthorized")
        if host.library is not library or library.service is not service or service.backup_paused:
            raise LibraryError("publication_target_unavailable")

    def admitted():
        admission()
        authorized()

    async def check():
        admitted()
        await host._call(
            partial(host.repository.require_collection, access, request["collection"]), read=True
        )
        admitted()

    await check()
    refresh = request["op"] == "target_current" and "operation" not in request
    target, binding = await _capture_current(host, request, admitted, refresh=refresh)
    observation = None
    if isinstance(target, VirtualNoteExecutionTarget):
        recovering = "operation" in request and await host.publications.has_recovery_binding(
            access, request
        )
        admitted()
        binding()
        frame, metadata = await _note_frame(target, recovering, binding)
        if refresh:
            observation = target.owner.observation
    else:
        frame, metadata = target.coordinator.data, {}

    # Both virtual transports can advance while the closing binding read is on
    # the worker. A reply must still describe the reviewed owner and revision.
    owner = target.coordinator
    revision = (
        metadata["note"]["revision"] if metadata else getattr(owner, "current_revision", None)
    )
    expected = NoteMessage if target.product == "Note" else LogicalMessage

    def current():
        authorized()
        binding()
        if type(frame) is not expected or getattr(owner, "current_revision", None) != revision:
            raise LibraryError("publication_target_unavailable")

    current()
    await check()
    # The carrier retains this check across serialization. Direct consumers
    # need the same final decision even without an enclosing check registry.
    current()
    register_check(current)
    # Reading a Note snapshot alone has no effects. A superseded review must
    # not advance the external-change baseline before the closing binding read.
    if observation is not None:
        observation.observed(frame)
    return dict(
        format=1,
        collection=request["collection"],
        target=request["target"],
        message=frame.to_data(),
        **metadata,
    )


async def _note_frame(target, recovering, binding):
    try:
        snapshot = await target.owner.snapshot()
    except OSError, ValueError:
        raise LibraryError("publication_target_unavailable") from None
    # A retired owner may no longer have a complete frame to decode.
    binding()
    if not snapshot["visible"]:
        if not recovering:
            raise LibraryError("publication_target_unavailable")
        # The exact terminal original remains available without reopening access to hidden content.
        note = {"revision": snapshot["revision"], "visible": False}
        return NoteMessage.blank(), {"note": note}
    note = {
        key: snapshot[key]
        for key in ("revision", "profile", "rotation_transition")
        if key in snapshot
    }
    return NoteMessage.from_data(snapshot["frame"]), {"note": note}


async def _capture_current(host, request, admission, *, refresh):
    library = host.library
    identity = request["target"]
    resolve = host.publications.resolve
    settings = epoch = profile = None

    async def initial_document():
        nonlocal settings, epoch, profile
        if library.shared_settings is None:
            loader = getattr(library, "connected_board_settings", None)
            if loader is None or await loader.load_existing() is None:
                raise LibraryError("shared_settings_unavailable")
        settings = library.shared_settings
        epoch = settings.host.execution_epoch
        participant = library.board_provisioning
        document, profile = await read_profile()
        if library.board_provisioning is not participant:
            raise LibraryError("publication_target_unavailable")
        return document

    async def read_profile():
        value = await settings.host.read(admission)
        if value.context[2] != request["collection"]:
            raise LibraryError("connected_library_changed")
        document = value.document()
        row = next((b for b in document.get("boards", ()) if b["board"] == identity), None)
        return document, row

    target = await capture_target(
        library, identity, resolve, purpose=TargetPurpose.CURRENT, read_document=initial_document
    )
    if isinstance(target, VirtualNoteExecutionTarget):
        return target, partial(target.check, library, resolve)

    def check_binding():
        if (
            library.shared_settings is not settings
            or settings.host.closed
            or settings.host.paused
            or settings.host.execution_epoch != epoch
            or host.publications.resolve is not resolve
        ):
            raise LibraryError("publication_target_unavailable")
        target.check_current_binding(library, resolve)

    check_binding()
    if refresh:
        await target.coordinator.async_request_refresh()
        admission()
        # Only a concurrent settings edit requires another profile read.
        if settings.host.execution_epoch != epoch:
            epoch = settings.host.execution_epoch
            _, latest = await read_profile()
            if latest != profile:
                raise LibraryError("publication_target_unavailable")
    reviewed = target.coordinator.data

    def verified():
        check_binding()
        if not target.coordinator.last_update_success or target.coordinator.data != reviewed:
            raise LibraryError("publication_target_unavailable")

    return target, verified
