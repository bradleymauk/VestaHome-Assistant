"""Product-specific schedule admission behind the shared schedule endpoint."""

import hashlib
import json
from datetime import UTC, datetime

from .domain.assistant_playground import VIRTUAL_NOTE_SCHEDULE_STORE_ID
from .domain.message import NoteMessage
from .domain.scheduling import ScheduleError, definition
from .schedule_wire import validate_request

_MUTATIONS = ("create", "edit", "resume", "delete", "delete_selected")


async def note_schedule_request(owner, request, timezone, admission, *, user_id=None):
    result = await execute_note_schedule(owner, request, timezone, admission, actor_id=user_id)
    return json.dumps(result, separators=(",", ":"))


def virtual_note_schedule_command(request, *, policy_revision):
    """Map authenticated carrier fields to a command for the virtual Note ledger."""
    op = request["op"]
    fields = {"product": "Note"}
    if op == "schedules":
        return fields | {"op": "list"}
    if op == "schedule_get":
        return fields | {
            "op": "get",
            "store_id": VIRTUAL_NOTE_SCHEDULE_STORE_ID,
            "generation": request["generation"],
            "id": request["id"],
        }
    if op == "schedule_original":
        return fields | {
            "op": "original",
            "store_id": request["store_id"],
            "operation": request["operation"],
        }
    if op == "schedule_change":
        if request["change"]["op"] in ("delete", "delete_selected") and not request["confirmed"]:
            raise ScheduleError("connected_confirmation_required")
        return fields | request["change"]
    if op == "schedule_retime":
        if request["policy_revision"] != policy_revision:
            raise ScheduleError("connected_unauthorized")
        if request["target_id"] != VIRTUAL_NOTE_SCHEDULE_STORE_ID:
            raise ScheduleError("target_unavailable")
        return fields | dict(
            op="retime",
            store_id=request["store_id"],
            generation=request["generation"],
            id=request["id"],
            revision=request["revision"],
            request_id=request["operation"],
            local=request["local"],
            repeat=request["repeat"],
        )
    raise ScheduleError("invalid_schedule_request")


async def execute_note_schedule(
    owner,
    request,
    timezone,
    admission,
    *,
    actor_id,
    before_commit=None,
    access=None,
    private=None,
    confirmed=False,
    quiet=None,
):
    """Use the same typed scheduling operation and receipt checks on both carriers."""
    if type(request) is not dict or request.get("product") != "Note":
        raise ScheduleError("invalid_schedule_request")
    retime = request.get("op") == "retime" and access is not None
    command = validate_request(
        {key: value for key, value in request.items() if key != "product"},
        allow_batch=True,
        allow_original=True,
        allow_retime=retime,
    )
    op = command["op"]
    generation = int(command.get("generation", "0"))
    if (
        op not in ("list", "get", "original", *_MUTATIONS)
        and not retime
        or command.get("store_id", VIRTUAL_NOTE_SCHEDULE_STORE_ID) != VIRTUAL_NOTE_SCHEDULE_STORE_ID
        or generation >= 2**53
    ):
        raise ScheduleError("invalid_schedule_request")

    row_revision = max(1, generation)
    if op in ("resume", "retime") and command["revision"] != row_revision:
        raise ScheduleError("stale_schedules")
    entries = command.get("entries")
    if entries is not None and any(row["revision"] != row_revision for row in entries):
        raise ScheduleError("stale_schedules")

    fields = definition(command["definition"], note_board=True) if op in ("create", "edit") else {}
    request_id = command.get("operation") if op == "original" else command.get("request_id")

    admission()
    actor = None
    if request_id is not None:
        if type(actor_id) is not str or not actor_id:
            raise ScheduleError("blocked")
        actor = hashlib.sha256(actor_id.encode()).hexdigest()
    if op == "list":
        result = await owner.schedules() if access is None else await owner.schedules(access, quiet)
    elif op == "get":
        result = await owner.schedule_preview(generation, command["id"], access)
    elif op == "original":
        result = await owner.schedule_original(actor, request_id, access, quiet)
    else:
        result = await owner.change_schedule(
            generation,
            op,
            datetime.now(UTC),
            row_id=command.get("id"),
            row_ids={row["id"] for row in entries} if entries is not None else None,
            local=fields.get("local", command.get("local")),
            repeat=fields.get("repeat", command.get("repeat")),
            timezone=timezone,
            proposed=NoteMessage.from_data(fields["message"]) if fields else None,
            admission=admission,
            operation=(actor, request_id),
            before_commit=before_commit,
            access=access,
            private=private,
            quiet=quiet,
            confirmed=confirmed,
        )
    admission()
    return result
