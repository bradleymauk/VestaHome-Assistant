"""HA-only admin/lifecycle adapter; no alternative provider or automatic retry."""

import asyncio
import json

import probatio
from homeassistant.components import websocket_api

from .domain.history import HistoryError
from .domain.library import LibraryError
from .domain.message import LogicalMessage
from .domain.scheduling import ScheduleError, definition
from .errors import LocalApiError
from .library_database import LibraryStorageError
from .library_host import DATA_KEY
from .library_websocket import _RequestLease
from .publication_author import ASSISTANT_ACTOR
from .schedule_runtime import ScheduleRuntime
from .schedule_wire import parse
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
        )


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

        result, failure = None, None
        try:
            request = parse(msg["payload"])
            if getattr(owner, "connected_schedules", None) is not None:
                raise LibraryError("connected_policy_required")
            from .computer_host import execution_guard

            computer_check = execution_guard(
                hass, connection, "publishing" if request["op"] == "publish_now" else "scheduling"
            )
            if request["op"] == "quiet" and getattr(owner, "connected_library", None) is not None:
                # Connected policy has one authoritative settings participant.
                # Computers and the HA browser use its role-guarded v2 API.
                raise LibraryError("connected_policy_required")
            if request["op"] in ("create", "edit"):
                fields = definition(request["definition"])
                board = _loaded_board(hass, fields["target_id"])
                if board is None or not board_visible(hass, fields["target_id"]):
                    raise LibraryError("target_unavailable")
                if getattr(board[1], "virtual", False):
                    try:
                        await owner.service.async_history_metadata()
                    except HistoryError:
                        raise LibraryError("history_required") from None
                else:
                    from ._protocol import encode_message

                    encode_message(
                        LogicalMessage.from_json(json.dumps(fields["message"])), **fields["options"]
                    )
            if request["op"] == "publish_now":
                from .attribution_store import PUBLICATION_ACTOR

                actor_context = PUBLICATION_ACTOR.set(ASSISTANT_ACTOR)
                try:
                    result = await scheduler.manual(msg["payload"], admission=admission)
                finally:
                    PUBLICATION_ACTOR.reset(actor_context)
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
                    before_commit=admission,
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
