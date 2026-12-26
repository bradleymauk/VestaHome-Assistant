"""Paired name and visibility edits use the HA Board Settings journal."""

from contextlib import nullcontext
from dataclasses import replace

from .board_management import target_edit
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.board_save import BoardSaveIntent
from .domain.board_settings import BoardSettingsError
from .domain.library import LibraryError
from .execution_targets import capture
from .physical_import import digest, native_owner


def _result(request, value, outcome, **details):
    field = "name" if request["op"].startswith("native_board_edit_name_") else "visible"
    return {
        "operation": request["operation"],
        "target": request["target"],
        "outcome": outcome,
        field: value,
        **details,
    }


def _admit_edit(request, value, baseline, retained, *, recovering, pending):
    """Resolve review and exact originals before allowing a new target write."""
    action = request["op"].rsplit("_", 1)[1]
    if action == "original":
        if pending:
            return _result(request, value, "recovery_required")
        if retained is not None:
            return _result(request, retained, "committed")
        return _result(request, value, "missing", baseline=baseline)
    if recovering:
        raise BoardSettingsError("board_save_recovery_required")
    if action == "review":
        return _result(request, value, "review", baseline=baseline)
    if (
        action != "commit"
        or retained is not None
        or request["baseline"] != baseline
        or request.get("name", request.get("visible")) == value
    ):
        raise BoardSettingsError("board_settings_changed")
    return None


def _target_binding(library, shared, identity):
    if identity == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
        note = library.note_playground
        if note is None:
            raise LibraryError("publication_target_unavailable")

        def note_current():
            # A visibility change advances the epoch, including our own commit.
            if library.note_playground is not note:
                raise LibraryError("publication_target_unavailable")

        return None, note, note_current

    participant = library.board_provisioning
    resolve = library.connected_library.publications.resolve
    if participant is None or resolve is None:
        raise LibraryError("publication_target_unavailable")
    binding = participant.host.current_bindings()
    document = shared.document()
    profile = next((row for row in document.get("boards", ()) if row["board"] == identity), None)
    product = profile.get("device_type", "Flagship") if profile is not None else "Flagship"
    target = capture(library, document, binding, identity, resolve, product=product)

    def binding_current():
        if library.board_provisioning is not participant or (
            participant.host.current_bindings() is not binding
        ):
            raise LibraryError("publication_target_unavailable")
        target.check(library, resolve)

    return target.native, None, binding_current


async def request_target_edit(editor, access, request, admission, fence, register_check):
    """Keep the target binding and review current under one native Settings lease."""
    library = editor.library
    shared, _rooms = await editor.state(access, request, admission)
    owner, owner_current = native_owner(editor.native, admission)
    manager = owner.management
    identity = request["target"]
    native, note, check_binding = _target_binding(library, shared, identity)
    rename = request["op"].startswith("native_board_edit_name_")
    actor, operation = access.actor.digest.hex(), request["operation"]
    original = (actor, request["collection"], operation, identity)

    def target_current():
        if owner.closed or owner.management is not manager:
            raise LibraryError("publication_target_unavailable")
        check_binding()

    def current():
        owner_current()
        target_current()

    register_check(target_current)

    async def run():
        with getattr(editor.native, "fence", nullcontext)():
            if rename:
                state, intent, retained = await manager.transaction.inspect(
                    owner_current, rename_owner=original
                )
                evidence = ["name", native]
            elif note is None:
                state, intent, retained = await manager.transaction.inspect(
                    owner_current, visibility_owner=original
                )
                value = state.is_visible(native)
                evidence = [native]
            else:
                state, intent = await manager.transaction.inspect(owner_current)
                revision, value, retained = await note.review_visibility(original[:3], current)
                evidence = [revision, value]
            current()
            rows = editor.native.capture()
            if rename:
                matches = [
                    row
                    for row in rows
                    if (row.virtual if note is not None else row.entry_id == native)
                ]
                if len(matches) != 1:
                    raise LibraryError("publication_target_unavailable")
                selected = matches[0]
                field = "note_name" if note is not None else "name"
                value = getattr(selected, field)
                if not value:
                    raise LibraryError("publication_target_unavailable")
            recovering = manager.needs_recovery(state, intent, rows)
            owner.state, owner.ready = state, not recovering
            token = manager.transaction.review_token(state, intent)
            reply = _admit_edit(
                request,
                value,
                digest([*original, *evidence, token]),
                retained,
                recovering=recovering,
                pending=(
                    intent is not None
                    and not intent.completed
                    and (intent.rename_owner if rename else intent.visibility_owner) == original
                ),
            )
            if reply is not None:
                return reply
            await library.connected_library._call(access.check)

            def reviewed_current():
                current()
                if manager.transaction.review_token(state, intent) != token:
                    raise BoardSettingsError("board_settings_changed")

            reviewed_current()
            if rename:
                after = tuple(
                    replace(row, **{field: request["name"]}) if row is selected else row
                    for row in rows
                )
                editor.native.validate(after)
                edit = BoardSaveIntent(
                    state,
                    state,
                    rows,
                    after,
                    actor_id=actor,
                    operation_id=operation,
                    rename=(request["collection"], identity),
                )
            elif note is not None:
                result = await manager.commit_note_visibility(
                    note,
                    revision,
                    request["visible"],
                    reviewed_current,
                    visibility_original=original[:3],
                    before_commit=fence.claim,
                )
                if not result["committed"]:
                    raise BoardSettingsError("board_settings_changed")
                return _result(request, result["visible"], "committed")

            else:
                proposed = target_edit(state, rows, editor.native, native, request["visible"])
                edit = BoardSaveIntent(
                    state,
                    proposed,
                    rows,
                    rows,
                    actor_id=actor,
                    operation_id=operation,
                    visibility_collection=request["collection"],
                    visibility_target=identity,
                )
            try:
                state = await manager.transaction.save(
                    edit,
                    current if rename else owner_current,
                    before_prepare=fence.claim,
                )
            except BoardSettingsError:
                # Only an exact original or a fresh Settings review can resolve this write.
                return _result(request, value, "recovery_required")
            owner.state, owner.ready = state, True
            manager.transaction.hiding = frozenset()
            from .refresh_changes import changed

            changed(owner, "boards")
            return _result(
                request, request["name"] if rename else state.is_visible(native), "committed"
            )

    async def guarded():
        # Keep transport failures intact across the Settings host's error boundary.
        try:
            return await run(), None
        except LibraryError as error:
            return None, error

    try:
        reply, error = await owner.run_management(
            guarded, owner_current, affects_native_state=rename or note is None
        )
    except BoardSettingsError as failure:
        raise LibraryError(failure.code) from None
    if error is not None:
        raise error
    return reply
