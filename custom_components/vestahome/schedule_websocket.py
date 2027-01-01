"""HA-only admin/lifecycle adapter; no alternative provider or automatic retry."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .domain.history import HistoryError, identity
from .domain.library import LibraryError
from .domain.publication_content import decode
from .domain.rotations import BoardRotation
from .domain.scheduling import ScheduleError, definition_content
from .errors import LocalApiError
from .frontend_targets import shared_execution_required
from .library_database import LibraryStorageError
from .library_host import DATA_KEY
from .library_websocket import _RequestLease
from .note_schedule_request import execute_note_schedule
from .publication_author import ASSISTANT_ACTOR
from .schedule_runtime import ScheduleRuntime
from .schedule_wire import NativeSchedulePayload, encode
from .websocket import _loaded_board

LEASE = "vestahome_schedule_request"


def setup_schedules(hass, owner):
    from .board_settings_host import board_visibility_stamp, board_visible

    def resolve(identity):
        target = _loaded_board(hass, identity)
        return target[1] if target else None

    async def prepare_settings():
        loader = getattr(owner, "connected_board_settings", None)
        if loader is not None:
            await loader.load_existing()
        elif getattr(owner, "connected_library", None) is not None:
            raise ScheduleError("quiet_hours_unavailable")

    if owner.scheduler is None:
        owner.scheduler = ScheduleRuntime(
            owner.service,
            resolve,
            lambda: hass.config.time_zone,
            shared_settings=lambda: owner.shared_settings,
            prepare_shared_settings=prepare_settings,
            target_visible=lambda identity: board_visible(hass, identity),
            target_visibility_stamp=lambda identity: board_visibility_stamp(hass, identity),
            owner=owner,
        )
        from .native_rotation_host import NativeRotationHost

        owner.scheduler.native_rotations = NativeRotationHost(owner.scheduler)


async def native_rotation_publication(host, request, user, admission, authority):
    from .native_rotation_host import native_rotation_actor

    op = request["op"]
    start = op == "rotation_start"
    expected = {"op", "target_id"}
    if op != "rotation_active":
        expected.add("operation")
    if start:
        expected |= {"definition", "confirmed"}
    if op == "rotation_stop":
        expected.add("revision")
    target = request.get("target_id")
    if (
        set(request) != expected
        or type(target) is not str
        or not 1 <= len(target) <= 64
        or start
        and type(request["confirmed"]) is not bool
        or op == "rotation_stop"
        and (type(request["revision"]) is not int or not 0 <= request["revision"] < 2**53)
    ):
        raise ScheduleError("invalid_schedule_request")
    if op == "rotation_active":
        return encode({"target_id": target, "original": await host.active(target, admission)})
    try:
        operation = identity(request["operation"])
    except ValueError:
        raise ScheduleError("invalid_schedule_request") from None
    actor = native_rotation_actor(getattr(user, "id", None))
    if start:
        rotation = decode({"version": 1, "kind": "rotation", "definition": request["definition"]})
        result = await host.start_now(
            target, operation, rotation, actor, admission, authority, confirmed=request["confirmed"]
        )
    elif op == "rotation_stop":
        result = await host.stop(
            target, admission, operation=operation, revision=request["revision"]
        )
    elif op == "rotation_stop_original":
        result = await host.read_stop_run_outcome(target, operation, admission)
    else:
        result = await host.original(target, operation, actor, admission)
    return encode({"target_id": target, "original": result})


@websocket_api.websocket_command(
    {
        probatio.Required("type"): "vestahome/schedules",
        probatio.Optional("payload"): object,
        str: object,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_schedules(hass, connection, msg):
    owner, user = hass.data.get(DATA_KEY), connection.user
    if set(msg) != {"id", "type", "payload"} or type(msg.get("payload")) is not str:
        connection.send_error(msg["id"], "invalid_schedule_request", "Invalid schedule request.")
        return
    if owner is None or owner.scheduler is None or LEASE in connection.subscriptions:
        connection.send_error(msg["id"], "schedules_unavailable", "Schedules are unavailable.")
        return
    lease = _RequestLease()
    connection.subscriptions[LEASE] = lease
    scheduler = owner.scheduler
    note = getattr(owner, "note_playground", None)

    try:
        from .computer_host import execution_guard
        from .execution_targets import review_schedule_write
        from .gateway_approvals import ApprovalError
        from .gateway_commit_fence import CommitFence

        result, failure = None, None
        try:
            payload = NativeSchedulePayload(msg["payload"])
            request = payload.value
            journal = payload.target_journal
            op = request.get("op")
            rotation = journal is None and op in (
                "rotation_start",
                "rotation_start_original",
                "rotation_active",
                "rotation_stop",
                "rotation_stop_original",
                "rotation_original",
                "rotation_acknowledge",
            )
            if journal is None and not rotation:
                request = payload.schedule
            computer_check = execution_guard(
                hass, connection, "publishing" if rotation or op == "publish_now" else "scheduling"
            )

            def authority():
                if connection.user is not user or user is None or not user.is_admin:
                    raise ScheduleError("unauthorized")
                if (
                    hass.data.get(DATA_KEY) is not owner
                    or owner.scheduler is not scheduler
                    or scheduler.closed
                    or (
                        (journal is not None or payload.installation)
                        and (note is None or owner.note_playground is not note)
                    )
                ):
                    raise ScheduleError("schedules_unavailable")
                computer_check()
                # Only an actor-bound native Note receipt survives provisioning.
                if (
                    (journal is not None and "collection" in request)
                    or (
                        shared_execution_required(owner)
                        and not (journal is not None and op == "original")
                    )
                    or (rotation and scheduler.native_rotations is None)
                ):
                    raise ScheduleError("connected_policy_required")

            def admission():
                # A started rotation retains authority beyond this request's lease.
                if not lease.active:
                    raise ScheduleError("blocked")
                authority()

            admission()
            if rotation and op not in ("rotation_original", "rotation_acknowledge"):
                result = await native_rotation_publication(
                    scheduler.native_rotations, request, user, admission, authority
                )
            elif rotation:
                confirm = request["op"] == "rotation_acknowledge"
                expected = {"op", "target_id"}
                if confirm:
                    expected |= {"operation", "revision", "frame", "confirm"}
                target_id = request.get("target_id")
                if (
                    set(request) != expected
                    or type(target_id) is not str
                    or not 1 <= len(target_id) <= 64
                    or confirm
                    and (
                        request["confirm"] is not True
                        or type(request["revision"]) is not int
                        or not 1 <= request["revision"] < 2**63
                    )
                ):
                    raise ScheduleError("invalid_schedule_request")
                if confirm:
                    try:
                        original = identity(request["operation"])
                    except ValueError:
                        raise ScheduleError("invalid_schedule_request") from None
                    result = await scheduler.native_rotations.review(
                        target_id,
                        admission,
                        original=original,
                        revision=request["revision"],
                        frame=request["frame"],
                    )
                else:
                    result = await scheduler.native_rotations.review(target_id, admission)
                result = encode({"target_id": target_id, "original": result})
            else:
                destination = None
                if op in ("create", "edit", "resume"):
                    if journal is not None:
                        target_id = journal
                    elif op == "resume":
                        state = await scheduler.call(
                            scheduler.store.read_snapshot, entry=request["id"]
                        )
                        admission()
                        if "connected" in state:
                            raise ScheduleError("connected_policy_required")
                        row = next(
                            (r for r in state.get("entries", ()) if r["id"] == request["id"]), None
                        )
                        if row is None:
                            raise ScheduleError("schedule_missing")
                        frame = decode(row["message"])
                        target_id = row["target_id"]
                    else:
                        fields = request["definition"]
                        frame = definition_content(fields)
                        target_id = fields["target_id"]
                    destination = await review_schedule_write(
                        owner, target_id, target_bound=journal is not None
                    )
                    if journal is None:
                        destination.require_content(frame)
                        target = _loaded_board(hass, target_id)
                        if target is None or target[1] is not destination.coordinator:
                            raise ScheduleError("target_unavailable")
                if journal is None and op in ("create", "edit"):
                    if type(frame) is BoardRotation:
                        from .native_rotation_host import validate_native_rotation

                        if (
                            getattr(target[1], "virtual", False)
                            or scheduler.native_rotations is None
                        ):
                            raise ScheduleError("target_unavailable")
                        validate_native_rotation(frame)
                    elif getattr(target[1], "virtual", False):
                        try:
                            await owner.service.async_history_metadata()
                        except HistoryError:
                            raise LibraryError("history_required") from None
                    else:
                        from ._protocol import publication_payload

                        publication_payload(frame, **fields["options"])

                def direct_admission():
                    admission()
                    if destination is not None:
                        destination.check_schedule_write()
                        if journal is None:
                            loaded = _loaded_board(hass, target_id)
                            if loaded is None or loaded[0] is not target[0]:
                                raise ScheduleError("target_unavailable")

                if journal is not None:
                    # The target commits under Current's existing loop admission fence.
                    result = encode(
                        await execute_note_schedule(
                            note,
                            request,
                            hass.config.time_zone,
                            direct_admission,
                            actor_id=getattr(user, "id", None),
                            scheduler=scheduler,
                        )
                    )
                elif request["op"] == "publish_now":
                    result = await scheduler.manual(
                        payload, admission=direct_admission, publisher=ASSISTANT_ACTOR
                    )
                else:
                    # Native HA state must be rechecked on the loop, even though
                    # SQLite invokes the final guard on its retained worker.
                    denial = "blocked"

                    def recheck():
                        nonlocal denial
                        try:
                            direct_admission()
                        except LibraryError as error:
                            # Preserve the reviewed reason across the memory-only
                            # permit. Never pass a live HA exception to the worker.
                            denial = error.code
                            raise

                    fence = CommitFence(recheck)

                    def commit():
                        try:
                            fence.claim()
                        except ApprovalError:
                            raise ScheduleError(denial) from None

                    try:
                        result = await owner.service.async_schedule_request(
                            payload,
                            hass.config.time_zone,
                            actor=ASSISTANT_ACTOR,
                            computer=connection.refresh_token_id
                            if hass.auth.async_get_refresh_token(
                                connection.refresh_token_id
                            ).token_type
                            != "normal"
                            else None,
                            is_visible=destination.matches if op == "resume" else None,
                            before_commit=commit,
                        )
                    finally:
                        fence.retire()
                    if request["op"] == "quiet":
                        scheduler.invalidate()
                    result = await payload.installation_result(result, note)
            admission()
        except (LibraryError, LibraryStorageError) as error:
            failure = error.code
        except LocalApiError as error:
            failure = error.code
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            failure = "schedules_unavailable"
        except Exception:
            failure = "schedules_unavailable"
        if not lease.active:
            return
        if failure:
            connection.send_error(
                msg["id"], failure, "Schedule action was not confirmed. Refresh before continuing."
            )
        else:
            connection.send_result(msg["id"], {"payload": result})
    finally:
        if connection.subscriptions.get(LEASE) is lease:
            connection.subscriptions.pop(LEASE)
        lease()
