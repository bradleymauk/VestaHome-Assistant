"""HA administrator/internal automation adapter to retained connected operations.

Service data never selects an actor, approval, receipt or Quiet Hours override.
The selected-origin publish_from_action bridge is separate and unchanged.
"""

import asyncio
import json
from uuid import UUID, uuid4

from .activity import CONTEXT, SOURCE
from .connected_library_authority import ServerActor
from .const import DOMAIN
from .domain.library import LibraryError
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
    state = receipt.get("state") if type(receipt) is dict else None
    status = {
        "published": "published",
        "running": "started",
        "blocked": "blocked",
        "expired": "blocked",
        "uncertain": "uncertain",
        "publishing": "uncertain",
    }.get(state, "uncertain")
    if status == "uncertain" and verified == "publish_failed":
        status = "failed"
    return dict(
        outcome=status,
        operation_id=operation,
        physical_animation_complete=False,
        rotation=rotation,
        retry_safe=False,
    )


async def target(connected, actor, check, collection, entry_id):
    targets = await request(connected, actor, check, "targets", collection=collection)
    identity = None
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
    if identity is None or identity not in {row["id"] for row in targets["targets"]}:
        raise LibraryError("publication_target_unavailable")
    return identity


async def execute(hass, call, *, operation_id=None):
    from .library_host import DATA_KEY
    from .websocket import _loaded_board

    if call.service not in SERVICES:
        raise LibraryError("invalid_operation")
    expected = {"config_entry_id"} | (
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
    board = _loaded_board(hass, call.data["config_entry_id"])
    library = hass.data.get(DATA_KEY)
    if board is None or library is None:
        raise LibraryError("publication_target_unavailable")
    entry, coordinator = board
    connected = library.connected_library

    def check():
        if (
            user_id
            and (not user.is_admin or not user.is_active)
            or _loaded_board(hass, entry.entry_id) != (entry, coordinator)
            or hass.data.get(DATA_KEY) is not library
            or library._stop_task is not None
            or library.service.backup_paused
            or library.connected_library is not connected
        ):
            raise LibraryError("connected_unauthorized")

    check()
    operation = operation_id or str(uuid4())
    if call.service == "refresh_board":
        await coordinator.async_request_refresh()
        check()
        return dict(
            outcome="refreshed" if coordinator.last_update_success else "failed",
            operation_id=operation,
            retry_safe=True,
        )
    if connected is None:
        raise LibraryError("connected_policy_required")
    actor = ServerActor(None, ASSISTANT_ACTOR, ASSISTANT_ACTOR, True)
    policy = await request(connected, actor, check, "policy")
    collection = policy["collection"]
    identity = await target(connected, actor, check, collection, entry.entry_id)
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
    captured = {"entry_id": entry.entry_id}
    capture = CAPTURE.set(captured)
    try:
        if call.service == "stop_rotation":
            return await stop_rotation(
                library, actor, check, identity, collection, operation, entry.entry_id, coordinator
            )
        rotation = call.service == "start_rotation"
        key = "rotation_id" if rotation else "saved_board_id"
        saved_id = str(UUID(call.data[key]))
        if saved_id != call.data[key] or not UUID(saved_id).int:
            raise LibraryError("invalid_operation")
        saved = await request(
            connected,
            actor,
            check,
            "rotation_get" if rotation else "get",
            identity=saved_id,
            presentation=True,
            **({"collection": collection} if rotation else {}),
        )
        ownership = saved.get("ownership") or {}
        if saved.get("trashed") or saved.get("private") or ownership.get("private"):
            raise LibraryError("connected_unauthorized")
        if rotation and not saved.get("available"):
            raise LibraryError("rotation_minimum")
        prefix = "rotation_" if rotation else ""
        fields = dict(collection=collection, operation=operation, target=identity)
        if rotation:
            fields.update(name=saved["name"], definition=saved["definition"])
        else:
            fields.update(message=saved["message"], options={}, source_id=saved_id)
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

    host = library.connected_rotations
    if host is None or host.closed:
        raise LibraryError("rotation_execution_unavailable")
    target_id = UUID(identity)
    schedules = library.connected_schedules
    binding = schedules.bindings()
    provider = getattr(library, "assistant_playground", None)
    virtual = provider() if provider else None
    physical = identity in binding.available and binding.native[identity] == native_entry
    if not physical and not (
        virtual and virtual.identity == identity and virtual.native == native_entry
    ):
        raise LibraryError("publication_target_unavailable")

    def current():
        check()
        if (
            host.closed
            or library.connected_rotations is not host
            or library.connected_schedules is not schedules
            or schedules.bindings() is not binding
            or host.resolve(native_entry) is not coordinator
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

            # This task belongs to this operation, not HA's independently
            # cancelled background bucket. Keep the target/fence owned until
            # the retained worker has actually settled, even on repeated cancel.
            work = asyncio.create_task(host.call(stop), name="VestaHome native Stop work")
            cancellation = None
            try:
                while True:
                    try:
                        run = await asyncio.shield(work)
                        break
                    except asyncio.CancelledError as error:
                        fence.retire()
                        if work.cancelled():
                            raise
                        if cancellation is None:
                            cancellation = error
                if cancellation is not None:
                    raise cancellation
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
                if cancellation is not None:
                    raise cancellation from None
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

        fields = {probatio.Required("config_entry_id"): str}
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
