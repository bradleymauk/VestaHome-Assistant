"""Paired Board settings use the HA-owned visibility and pause journal."""

from contextlib import nullcontext

from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.board_save import BoardSaveIntent
from .domain.board_settings import BoardSettingsError
from .domain.library import LibraryError
from .execution_targets import capture
from .physical_import import digest, native_owner


async def request_visibility(editor, access, request, admission, fence, register_check):
    library = editor.library
    shared, _rooms = await editor.state(access, request, admission)
    owner, owner_current = native_owner(editor.native, admission)
    if request["target"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID:

        async def run_note():
            try:
                return await request_note_visibility(
                    editor, access, request, owner, owner_current, fence, register_check
                ), None
            except LibraryError as error:
                return None, error

        try:
            reply, error = await owner.run_management(
                run_note, owner_current, affects_native_state=False
            )
        except BoardSettingsError as error:
            raise LibraryError(error.code) from None
        if error is not None:
            raise error
        return reply
    participant = library.board_provisioning
    resolve = library.connected_library.publications.resolve
    if participant is None or resolve is None:
        raise LibraryError("publication_target_unavailable")
    binding = participant.host.current_bindings()
    document = shared.document()
    identity = request["target"]
    profile = next((row for row in document.get("boards", ()) if row["board"] == identity), None)
    product = profile.get("device_type", "Flagship") if profile is not None else "Flagship"
    target = capture(library, document, binding, identity, resolve, product=product)
    manager = owner.management
    actor, operation = access.actor.digest.hex(), request["operation"]
    action = request["op"].removeprefix("native_board_edit_visibility_")

    def binding_current():
        if (
            owner.closed
            or owner.management is not manager
            or library.board_provisioning is not participant
            or participant.host.current_bindings() is not binding
        ):
            raise LibraryError("publication_target_unavailable")
        target.check(library, resolve)

    register_check(binding_current)

    def current():
        owner_current()

    async def run():
        with getattr(editor.native, "fence", nullcontext)():
            state, receipt = await manager.transaction.inspect(current)
            rows = editor.native.capture()
            recovering = manager.needs_recovery(state, receipt, rows)
            owner.state, owner.ready = state, not recovering
            baseline = manager.transaction.review_token(state, receipt)
            if action == "original":
                matched = (
                    receipt is not None
                    and receipt.actor_id == actor
                    and receipt.operation_id == operation
                    and target.native in (set(receipt.before.hidden) ^ set(receipt.after.hidden))
                )
                outcome = (
                    ("recovery_required" if recovering else "committed") if matched else "missing"
                )
                return reply(
                    state, outcome, **({"baseline": baseline} if outcome == "missing" else {})
                )
            if recovering:
                raise BoardSettingsError("board_save_recovery_required")
            if action == "review":
                return reply(state, "review", baseline=baseline)
            if receipt is not None and receipt.operation_id == operation:
                raise BoardSettingsError("board_settings_changed")
            if request["baseline"] != baseline or request["visible"] == state.is_visible(
                target.native
            ):
                raise BoardSettingsError("board_settings_changed")
            proposed = proposed_settings(
                state, rows, editor.native, target.native, request["visible"]
            )
            await library.connected_library._call(access.check)
            current()
            try:
                state = await manager.transaction.save(
                    BoardSaveIntent(
                        state, proposed, rows, rows, actor_id=actor, operation_id=operation
                    ),
                    current,
                    before_prepare=fence.claim,
                )
            except BoardSettingsError:
                # Only an exact original or a fresh Settings review can resolve this write.
                return reply(state, "recovery_required")
            owner.state, owner.ready = state, True
            manager.transaction.hiding = frozenset()
            from .refresh_changes import changed

            changed(owner, "boards")
            return reply(state, "committed")

    def reply(state, outcome, **details):
        return {
            "operation": operation,
            "target": request["target"],
            "outcome": outcome,
            "visible": state.is_visible(target.native),
            **details,
        }

    try:
        return await owner.run_management(run, current)
    except BoardSettingsError as error:
        raise LibraryError(error.code) from None


async def request_note_visibility(editor, access, request, owner, admission, fence, register_check):
    """Use the shared wire review and original lookup with the Note preference owner."""
    library = editor.library
    note = library.note_playground
    if note is None:
        raise LibraryError("publication_target_unavailable")

    def note_current():
        if library.note_playground is not note:
            raise LibraryError("publication_target_unavailable")

    def current():
        admission()
        note_current()

    register_check(note_current)
    operation, target = request["operation"], request["target"]
    original = (access.actor.digest.hex(), request["collection"], operation)
    action = request["op"].removeprefix("native_board_edit_visibility_")
    revision, visible, retained = await note.review_visibility(original, current)
    baseline = digest([*original, target, revision, visible])
    reply = {"operation": operation, "target": target, "visible": visible}
    if action == "original":
        return reply | (
            {"outcome": "committed", "visible": retained}
            if retained is not None
            else {"outcome": "missing", "baseline": baseline}
        )
    if action == "review":
        return reply | {"outcome": "review", "baseline": baseline}
    if retained is not None or request["baseline"] != baseline or request["visible"] == visible:
        raise BoardSettingsError("board_settings_changed")
    await library.connected_library._call(access.check)
    result = await owner.management.commit_note_visibility(
        note,
        revision,
        request["visible"],
        current,
        visibility_original=original,
        before_commit=fence.claim,
    )
    if not result["committed"]:
        raise BoardSettingsError("board_settings_changed")
    return reply | {"outcome": "committed", "visible": result["visible"]}


def proposed_settings(state, rows, native, identity, visible):
    configured = {row.entry_id for row in rows}
    if identity not in configured:
        raise BoardSettingsError("board_settings_changed")
    hidden = set(state.hidden)
    if visible:
        hidden.discard(identity)
    else:
        hidden.add(identity)
    profiles = dict(state.profiles)
    return state.edit(
        {
            "revision": str(state.revision),
            "preferred_entry_id": state.preferred,
            "appearances": [
                {
                    "entry_id": key,
                    "appearance": profiles.get(key) or native.appearance(key) or "Black",
                }
                for key in sorted(configured)
            ],
        },
        configured,
        hidden_entry_ids=sorted(hidden),
    )
