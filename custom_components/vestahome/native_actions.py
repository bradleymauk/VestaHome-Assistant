"""HA administrator/internal automation adapter to retained connected operations.

Service data never selects an actor, approval, receipt or Quiet Hours override.
The selected-origin publish_from_action bridge keeps its own context fence.
"""

import asyncio
import json
from uuid import UUID, uuid4

from .activity import CONTEXT, SOURCE
from .connected_library_authority import ServerActor
from .const import DOMAIN
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError
from .domain.publication import PublicationOutcome
from .native_action_result import CAPTURE
from .publication_author import ASSISTANT_ACTOR, assistant_group
from .publish_action_dispatch import ACTION_ORIGIN

SERVICES = {"publish_saved_board", "start_rotation", "stop_rotation", "refresh_board"}


async def request(connected, actor, check, op, **fields):
    check()
    response = await connected.request(actor, json.dumps(dict(version=2, op=op, **fields)), check)
    check()
    return json.loads(response)["result"]


def outcome(receipt, operation, *, rotation=False, verified=None):
    status = PublicationOutcome.from_receipt(receipt, rotation=rotation, verified=verified)
    return dict(
        outcome=status.value,
        operation_id=operation,
        physical_animation_complete=False,
        rotation=rotation,
        retry_safe=False,
    )


async def resolve_publication_target(
    connected, actor, check, collection, entry_id, *, product="Flagship"
):
    fields = {"format": 2} if product == "Note" else {}
    targets = await request(connected, actor, check, "targets", collection=collection, **fields)
    identity = VIRTUAL_NOTE_PLAYBACK_TARGET_ID if entry_id == NOTE_HISTORY_TARGET else None
    # Public target carriers intentionally omit native entry IDs. Resolve the
    # exact native binding instead of choosing a target by display name.
    if identity is None:
        library = connected.library
        schedules = library.connected_schedules
        binding = schedules.bindings() if schedules is not None else None
        if binding is not None:
            identity = next(
                (key for key in binding.available if binding.native[key] == entry_id), None
            )
        provider = getattr(library, "assistant_playground", None)
        virtual = provider() if provider else None
        if virtual and virtual.native == entry_id:
            identity = virtual.identity
    if identity is None or not any(
        row["id"] == identity
        and row.get("product", "Flagship") == product
        and row.get("visible", True)
        for row in targets["targets"]
    ):
        raise LibraryError("publication_target_unavailable")
    return identity


async def execute(hass, call, *, operation_id=None):
    from .library_host import DATA_KEY
    from .native_publication import is_current_target
    from .websocket import _loaded_board

    if call.service not in SERVICES:
        raise LibraryError("invalid_operation")
    selector = "device_id" if "device_id" in call.data else "config_entry_id"
    expected = {selector} | (
        {"saved_board_id"}
        if call.service == "publish_saved_board"
        else {"rotation_id"}
        if call.service == "start_rotation"
        else set()
    )
    if set(call.data) != expected:
        raise LibraryError("invalid_operation")
    user_id = getattr(call.context, "user_id", None)
    user = await hass.auth.async_get_user(user_id) if user_id else None
    if user_id and (user is None or not user.is_admin or not user.is_active):
        raise LibraryError("connected_unauthorized")
    selected = call.data[selector]

    def resolve_device():
        if selector == "config_entry_id":
            return selected, selected
        from homeassistant.helpers import device_registry

        from .native_board_events import device_scope

        return device_scope(hass, device_registry.async_get(hass).async_get(selected))

    binding = resolve_device()
    if binding is None:
        raise LibraryError("publication_target_unavailable")
    entry_id, native = binding
    board = _loaded_board(hass, entry_id)
    library = hass.data.get(DATA_KEY)
    if board is None or library is None:
        raise LibraryError("publication_target_unavailable")
    entry, coordinator = board
    entry_product = getattr(coordinator, "product", "Flagship")
    note = None
    if native == NOTE_HISTORY_TARGET:
        from .execution_targets import review_virtual_note_target

        if not getattr(coordinator, "virtual", False):
            raise LibraryError("publication_target_unavailable")
        note = review_virtual_note_target(library, VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
    product = "Note" if note is not None else entry_product
    connected = library.connected_library

    def check():
        if (
            user_id
            and (not user.is_admin or not user.is_active)
            or resolve_device() != binding
            or entry.entry_id != entry_id
            or not is_current_target(
                lambda: _loaded_board(hass, entry.entry_id), entry, coordinator, entry_product
            )
            or hass.data.get(DATA_KEY) is not library
            or library._stop_task is not None
            or library.service.backup_paused
            or library.connected_library is not connected
        ):
            raise LibraryError("connected_unauthorized")
        if note is not None:
            note.check(library, None)

    check()
    operation = operation_id or str(uuid4())
    if call.service == "refresh_board":
        if note is not None:
            await note.check_visible(library)
        else:
            await coordinator.async_request_refresh()
        check()
        return dict(
            outcome="refreshed"
            if note is not None or coordinator.last_update_success
            else "failed",
            operation_id=operation,
            retry_safe=True,
        )
    from .frontend_targets import shared_execution_required

    if call.service == "stop_rotation" and not shared_execution_required(library):
        scheduler = getattr(library, "scheduler", None)
        rotations = getattr(scheduler, "native_rotations", None)
        if (
            rotations is None
            or getattr(coordinator, "product", None) not in ("Flagship", "Note")
            or getattr(coordinator, "virtual", False)
        ):
            raise LibraryError("connected_policy_required")

        def native_check():
            check()
            if (
                library.scheduler is not scheduler
                or scheduler.native_rotations is not rotations
                or shared_execution_required(library)
            ):
                raise LibraryError("connected_policy_required")

        result = await rotations.stop(entry.entry_id, native_check)
        return dict(
            outcome="idle"
            if result is None
            else "uncertain"
            if result["state"] == "uncertain"
            else "stopped",
            operation_id=operation,
            retry_safe=False,
        )
    if connected is None:
        raise LibraryError("connected_policy_required")
    actor = ServerActor(None, ASSISTANT_ACTOR, ASSISTANT_ACTOR, True)
    policy = await request(connected, actor, check, "policy")
    collection = policy["collection"]
    identity = await resolve_publication_target(
        connected, actor, check, collection, native, product=product
    )
    from .publish_actions_host import KEY as ACTIONS_KEY

    actions = hass.data.get(ACTIONS_KEY)
    nested = (
        ACTION_ORIGIN.get() or actions is not None and actions.dispatcher.originated(call.context)
    )
    if nested and call.service == "start_rotation":
        # A future scheduler tick cannot inherit this script's transient origin.
        # Do not admit a run that could restart its attached script recursively.
        raise LibraryError("publish_action_rotation_unsupported")
    origin = ACTION_ORIGIN.set(bool(nested))
    context, source = CONTEXT.set(call.context), SOURCE.set("manual")
    captured = {"entry_id": native}
    capture = CAPTURE.set(captured)
    try:
        if call.service == "stop_rotation":
            return await stop_rotation(
                library,
                actor,
                check,
                identity,
                collection,
                operation,
                native,
                note.owner if note is not None else coordinator,
            )
        rotation = call.service == "start_rotation"
        key = "rotation_id" if rotation else "saved_board_id"
        saved_id = str(UUID(call.data[key]))
        if saved_id != call.data[key] or not UUID(saved_id).int:
            raise LibraryError("invalid_operation")
        product_fields = {"product": "Note"} if product == "Note" else {}
        saved = await request(
            connected,
            actor,
            check,
            "rotation_get" if rotation else "get",
            identity=saved_id,
            **({"presentation": True} if rotation or not product_fields else {}),
            **({"collection": collection} if rotation else {}),
            **product_fields,
        )
        ownership = saved.get("ownership") or {}
        if saved.get("trashed") or saved.get("private") or ownership.get("private"):
            raise LibraryError("connected_unauthorized")
        if rotation and not saved.get("available"):
            raise LibraryError("rotation_minimum")
        prefix = "rotation_" if rotation else ""
        fields = dict(collection=collection, operation=operation, target=identity)
        if rotation:
            revision = saved.get("revision")
            if not isinstance(revision, str):
                raise LibraryError("invalid_publication")
            fields.update(
                name=saved["name"],
                definition=saved["definition"],
                source_id=saved_id,
                revision=revision,
                **product_fields,
            )
        else:
            message = saved["message"]
            if product_fields:
                from .domain.message import NoteMessage
                from .domain.publication_content import encode

                message = encode(NoteMessage.from_data(message))
            fields.update(message=message, options={}, source_id=saved_id)
            if note is not None:
                snapshot = await note.check_visible(library)
                fields["note_revision"] = str(snapshot["revision"])
        prepared = await request(connected, actor, check, prefix + "publish_prepare", **fields)
        # Automations never manufacture an interactive approval. Quiet Hours
        # and conflicting rotation review remain in the VestaHome workspace.
        if prepared.get("quiet_blocked") or prepared.get("active_run") is not None:
            return dict(
                outcome="blocked",
                operation_id=operation,
                retry_safe=False,
                reason="review_required",
            )
        try:
            receipt = await request(
                connected,
                actor,
                check,
                prefix + "publish_execute",
                collection=collection,
                operation=operation,
                permit=prepared["permit"],
                confirmed=False,
            )
        except Exception:
            # A lost reply permits an original read only, never another execute.
            try:
                receipt = await request(
                    connected,
                    actor,
                    check,
                    prefix + "publish_original",
                    collection=collection,
                    operation=operation,
                    **({} if rotation else {"permit": prepared["permit"]}),
                )
            except Exception:
                receipt = None
        return outcome(receipt, operation, rotation=rotation, verified=captured.get("outcome"))
    finally:
        CAPTURE.reset(capture)
        SOURCE.reset(source)
        CONTEXT.reset(context)
        ACTION_ORIGIN.reset(origin)


async def stop_rotation(
    library, actor, check, identity, collection, operation, native_entry, coordinator
):
    from threading import Event

    from .domain.connected_access import Resource
    from .domain.rotation_execution import RunStatus
    from .gateway_commit_fence import CommitFence
    from .rotation_run_records import RotationRuns
    from .rotation_runtime import finish_rotation_work

    host = library.connected_rotations
    if host is None or host.closed:
        raise LibraryError("rotation_execution_unavailable")
    target_id = UUID(identity)
    schedules = library.connected_schedules
    is_note = native_entry == NOTE_HISTORY_TARGET and identity == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
    binding = None if is_note else schedules.bindings()
    provider = getattr(library, "assistant_playground", None)
    virtual = provider() if provider else None
    physical = (
        binding is not None
        and identity in binding.available
        and binding.native[identity] == native_entry
    )
    if (
        not is_note
        and not physical
        and not (virtual and virtual.identity == identity and virtual.native == native_entry)
    ):
        raise LibraryError("publication_target_unavailable")

    def current():
        check()
        if (
            host.closed
            or library.connected_rotations is not host
            or library.connected_schedules is not schedules
            or (not is_note and schedules.bindings() is not binding)
            or (library.note_playground if is_note else host.resolve(native_entry))
            is not coordinator
            or library.service._startup_collection != collection
            or getattr(library, "assistant_playground", None) is not provider
            or provider is not None
            and provider() != virtual
        ):
            raise LibraryError("publication_target_unavailable")

    current()
    fence = CommitFence(current)
    claimed = Event()
    library.service._gateway_fences.add(fence)
    try:
        async with host.runtime.operation(), host.runtime.gate(target_id):
            current()

            def stop():
                access = host.connected.authority.capture(actor)
                if access.decision("Publish", Resource("LibraryItem")) != "Allowed":
                    raise LibraryError("connected_unauthorized")

                def transaction(operation, *, write=False):
                    def commit():
                        access.check()
                        fence.claim()
                        claimed.set()
                        access.check()

                    return host.connected.repository._transaction(
                        lambda catalog: operation(catalog.records),
                        access=access,
                        write=write,
                        before_commit=commit if write else None,
                        rotation=True,
                    )

                store = RotationRuns(transaction, host.available)
                run = store.active(target_id)
                if run is None:
                    return None
                if run.group != assistant_group(collection):
                    raise LibraryError("connected_unauthorized")
                # Target links retain terminal originals. They are evidence,
                # not active work to stop or announce as newly interrupted.
                if run.status not in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}:
                    return None
                if run.status == RunStatus.UNCERTAIN:
                    return run
                return store.end(run.id, RunStatus.INTERRUPTED)

            try:
                run = await finish_rotation_work(
                    host.call(stop), name="VestaHome native Stop work", retire=fence.retire
                )
                current()
                if run is not None and run.status != RunStatus.UNCERTAIN:
                    host.runtime.clocks.pop(target_id, None)
                    host.runtime.notify_activity(run, "interrupted")
                return dict(
                    outcome="uncertain"
                    if run is not None and run.status == RunStatus.UNCERTAIN
                    else "stopped"
                    if run is not None
                    else "idle",
                    operation_id=operation,
                    retry_safe=False,
                )
            except Exception:
                if not claimed.is_set():
                    raise
                # Claim permits COMMIT; a lost result or late scope refusal
                # cannot prove rollback. Retain originals, never replay/ACK.
                return dict(outcome="uncertain", operation_id=operation, retry_safe=False)
    finally:
        fence.retire()
        library.service._gateway_fences.discard(fence)


def setup(hass):
    import probatio
    from homeassistant.core import SupportsResponse
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.service import async_register_admin_service

    from .native_board_events import KEY

    hass.data[KEY] = True

    def handler(name):
        async def call_service(call):
            operation_id = str(uuid4())
            try:
                result = await execute(hass, call, operation_id=operation_id)
            except asyncio.CancelledError:
                raise
            except LibraryError as error:
                if error.code not in {
                    "connected_unauthorized",
                    "invalid_operation",
                    "publication_target_unavailable",
                    "connected_policy_required",
                    "rotation_minimum",
                    "publish_action_rotation_unsupported",
                    "quiet_hours_active",
                    "publication_confirmation_required",
                    "rotation_conflict",
                }:
                    result = dict(outcome="uncertain", operation_id=operation_id, retry_safe=False)
                else:
                    result = dict(
                        outcome="blocked",
                        reason=error.code,
                        operation_id=operation_id,
                        retry_safe=False,
                    )
            except Exception:
                result = dict(outcome="uncertain", operation_id=operation_id, retry_safe=False)
            if not call.return_response and result["outcome"] in {"blocked", "failed", "uncertain"}:
                raise HomeAssistantError(
                    "VestaHome action did not complete. Inspect its result in VestaHome before retrying."
                )
            return result if call.return_response else None

        # Existing entry-directed automations address the entry's primary board.
        # The editor offers the device picker. execute() rejects both or neither.
        fields = {probatio.Optional("device_id"): str, probatio.Optional("config_entry_id"): str}
        if name in {"publish_saved_board", "start_rotation"}:
            fields[
                probatio.Required(
                    "saved_board_id" if name == "publish_saved_board" else "rotation_id"
                )
            ] = str
        async_register_admin_service(
            hass,
            DOMAIN,
            name,
            call_service,
            probatio.Schema(fields),
            supports_response=SupportsResponse.OPTIONAL,
        )

    for name in SERVICES:
        handler(name)
