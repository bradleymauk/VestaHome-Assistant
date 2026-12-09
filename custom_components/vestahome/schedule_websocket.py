"""HA-only admin/lifecycle adapter; no alternative provider or automatic retry."""

import asyncio

import probatio
from homeassistant.components import websocket_api

from .domain.history import HistoryError, identity
from .domain.library import LibraryError
from .domain.publication_content import decode, product
from .domain.rotations import BoardRotation
from .domain.scheduling import ScheduleError, definition
from .errors import LocalApiError
from .frontend_targets import shared_execution_required
from .library_database import LibraryStorageError
from .library_host import DATA_KEY
from .library_websocket import _RequestLease
from .note_schedule_request import note_schedule_request
from .publication_author import ASSISTANT_ACTOR
from .schedule_runtime import ScheduleRuntime
from .schedule_wire import NATIVE_SCHEDULE_MAX_BYTES, decode_request, encode, validate_request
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

    async def dispatch_note(now, *, started):
        async def review(rows):
            connected = owner.connected_library
            if connected is None:
                raise ScheduleError("connected_policy_required")
            return await connected.review_note_schedule_execution(rows)

        await note.dispatch_schedules(
            now, started=started, review_owned=review if shared_execution_required(owner) else None
        )

    if owner.scheduler is None:
        note = getattr(owner, "note_playground", None)
        owner.scheduler = ScheduleRuntime(
            owner.service,
            resolve,
            lambda: hass.config.time_zone,
            shared_settings=lambda: owner.shared_settings,
            prepare_shared_settings=prepare_settings,
            target_visible=lambda identity: board_visible(hass, identity),
            target_visibility_stamp=lambda identity: board_visibility_stamp(hass, identity),
            dispatch_additional_target=dispatch_note if note is not None else None,
            direct_note_allowed=lambda: not shared_execution_required(owner),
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

    def computer_check():
        return None

    def admission():
        computer_check()
        # Reply fencing alone cannot prevent dispatch after a storage await.
        if (
            not lease.active
            or connection.user is not user
            or user is None
            or not user.is_admin
            or hass.data.get(DATA_KEY) is not owner
            or owner.scheduler is not scheduler
            or scheduler.closed
        ):
            raise ScheduleError("blocked")

    try:
        from .board_settings_host import board_visible
        from .computer_host import execution_guard

        result, failure = None, None
        try:
            request = decode_request(msg["payload"], NATIVE_SCHEDULE_MAX_BYTES)
            if request.get("product") == "Note":
                if note is None:
                    raise ScheduleError("schedules_unavailable")
                computer_check = execution_guard(hass, connection, "scheduling")

                def note_admission():
                    admission()
                    if getattr(owner, "note_playground", None) is not note:
                        raise ScheduleError("schedules_unavailable")

                if shared_execution_required(owner) and not (
                    request.get("op") == "original" and "collection" not in request
                ):
                    raise ScheduleError("connected_policy_required")
                else:
                    if "collection" in request:
                        raise ScheduleError("connected_policy_required")
                    result = await note_schedule_request(
                        note,
                        request,
                        hass.config.time_zone,
                        note_admission,
                        user_id=getattr(user, "id", None),
                    )
                note_admission()
            elif request.get("op") in (
                "rotation_start",
                "rotation_start_original",
                "rotation_active",
                "rotation_stop",
                "rotation_stop_original",
            ):
                if shared_execution_required(owner) or scheduler.native_rotations is None:
                    raise ScheduleError("connected_policy_required")
                computer_check = execution_guard(hass, connection, "publishing")

                def authority():
                    computer_check()
                    if (
                        connection.user is not user
                        or user is None
                        or not user.is_admin
                        or hass.data.get(DATA_KEY) is not owner
                        or owner.scheduler is not scheduler
                        or shared_execution_required(owner)
                    ):
                        raise ScheduleError("blocked")

                result = await native_rotation_publication(
                    scheduler.native_rotations, request, user, admission, authority
                )
                admission()
            elif request.get("op") in ("rotation_original", "rotation_acknowledge"):
                if shared_execution_required(owner) or scheduler.native_rotations is None:
                    raise ScheduleError("connected_policy_required")
                computer_check = execution_guard(hass, connection, "publishing")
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
                admission()
                result = encode({"target_id": target_id, "original": result})
            else:
                validate_request(request, native_original=True)
                if shared_execution_required(owner):
                    raise LibraryError("connected_policy_required")
                computer_check = execution_guard(
                    hass,
                    connection,
                    "publishing" if request["op"] == "publish_now" else "scheduling",
                )
                if (
                    request["op"] == "quiet"
                    and getattr(owner, "connected_library", None) is not None
                ):
                    # Connected policy has one authoritative settings participant.
                    # Computers and the HA browser use its role-guarded v2 API.
                    raise LibraryError("connected_policy_required")
                target = None
                if request["op"] in ("create", "edit"):
                    fields = definition(request["definition"])
                    target_id = fields["target_id"]
                    target = _loaded_board(hass, target_id)
                    if target is None or not board_visible(hass, target_id):
                        raise LibraryError("target_unavailable")
                    frame = decode(fields["message"])
                    if product(frame) != getattr(target[1], "product", "Flagship"):
                        raise LibraryError("target_unavailable")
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
                    if shared_execution_required(owner):
                        raise ScheduleError("connected_policy_required")
                    if target is not None:
                        loaded = _loaded_board(hass, target_id)
                        if (
                            loaded is None
                            or loaded[0] is not target[0]
                            or loaded[1] is not target[1]
                            or not board_visible(hass, target_id)
                        ):
                            raise ScheduleError("target_unavailable")

                if request["op"] == "publish_now":
                    result = await scheduler.manual(
                        msg["payload"], admission=direct_admission, publisher=ASSISTANT_ACTOR
                    )
                else:
                    result = await owner.service.async_schedule_request(
                        msg["payload"],
                        hass.config.time_zone,
                        actor=ASSISTANT_ACTOR,
                        computer=connection.refresh_token_id
                        if hass.auth.async_get_refresh_token(connection.refresh_token_id).token_type
                        != "normal"
                        else None,
                        is_visible=lambda identity: board_visible(hass, identity),
                        before_commit=direct_admission,
                    )
                    if request["op"] == "quiet":
                        owner.scheduler.invalidate()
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
        if connection.user is not user or user is None or not user.is_admin:
            connection.send_error(msg["id"], "unauthorized", "Administrator access is required.")
        elif hass.data.get(DATA_KEY) is not owner or owner.scheduler.closed:
            connection.send_error(msg["id"], "schedules_unavailable", "Schedules are unavailable.")
        elif failure:
            connection.send_error(
                msg["id"], failure, "Schedule action was not confirmed. Refresh before continuing."
            )
        else:
            connection.send_result(msg["id"], {"payload": result})
    finally:
        if connection.subscriptions.get(LEASE) is lease:
            connection.subscriptions.pop(LEASE)
        lease()
