"""One occurrence edit for store-scoped and target-scoped journals."""

from copy import deepcopy

from .history import identity
from .publication_content import encode
from .scheduling import (
    ScheduleError,
    definition_content,
    demand_reservation,
    reservation_transition,
)


def edit_occurrences(
    rows,
    command,
    now,
    timezone,
    *,
    adjacent=(),
    visible=None,
    decorate=None,
    parent_revision=None,
    prefix="",
):
    """Return replacement rows and the reservation to fence in the committing transaction.

    A target journal fences the whole list at its Current revision. An executor
    journal also has per-occurrence revisions and can retain in-flight claims.
    Untouched rows may be metadata only and must not be re-encoded as definitions.
    """
    action = command["op"]

    def revision(row):
        return parent_revision if parent_revision is not None else row["revision"]

    if action == "delete_selected":
        if command.get("confirm") is not True:
            raise ScheduleError("invalid_schedule_request")
        selected = {entry["id"]: entry["revision"] for entry in command["entries"]}
        removing = [row for row in rows if row["id"] in selected]
        if not selected or len(removing) != len(selected):
            raise ScheduleError("invalid_note_schedule" if prefix else "stale_schedules")
        if any(revision(row) != selected[row["id"]] for row in removing):
            raise ScheduleError("stale_schedules")
        if any(row["state"] == "claimed" for row in removing):
            raise ScheduleError("schedule_running")
        return [row for row in rows if row["id"] not in selected], None

    key = command["id"]
    row = next((item for item in rows if item["id"] == key), None)
    if row is not None and row["state"] == "claimed":
        raise ScheduleError("schedule_running")
    if action == "create":
        if row is not None:
            raise ScheduleError("invalid_note_schedule" if prefix else "schedule_identity_reused")
        identity(key)
    elif row is None:
        if action == "retime":
            raise ScheduleError("stale_schedules")
        raise ScheduleError(
            "invalid_note_schedule" if prefix and action != "reauthorize" else "schedule_missing"
        )
    elif action == "delete":
        return [item for item in rows if item is not row], None
    elif action in ("resume", "retime") and command["revision"] != revision(row):
        raise ScheduleError("stale_schedules")

    candidate = deepcopy(row) if row else {"id": key}
    if action == "reauthorize":
        if decorate is None:
            raise ScheduleError("connected_policy_required")
    elif action == "resume":
        if visible is None or not visible(row["target_id"]):
            raise ScheduleError("target_unavailable")
        candidate.update(
            reservation_transition(
                row, command.get("local"), row["zone"], now, resume=True, prefix=prefix
            )
        )
    elif action in ("create", "edit", "retime"):
        fields = command.get("definition")
        if action == "retime":
            message = row["message"]
            fields = command["timing"] | dict(
                message=message if parent_revision is None else message["frame"],
                options=row["options"],
            )
        content = definition_content(fields, note_board=parent_revision is not None)
        if parent_revision is not None:
            fields = fields | {"message": encode(content)}
        if row is not None and any(
            fields.get(key, row[key]) != row[key] for key in ("message", "options")
        ):
            raise ScheduleError("invalid_schedule_edit")
        transition = reservation_transition(row, fields["local"], timezone, now, prefix=prefix)
        candidate.update(fields | transition, zone=timezone)
        if parent_revision is None:
            candidate.setdefault("series_id", key)
            candidate.update(reason="", claim=None)
        else:
            candidate.pop("series", None)
            candidate.pop("reason", None)
    else:
        raise ScheduleError("invalid_schedule_request")
    if parent_revision is None:
        candidate["revision"] = candidate.get("revision", 0) + 1
    if action != "reauthorize":
        demand_reservation(candidate, rows, adjacent, prefix=prefix)
    if decorate is not None:
        decorate(candidate)
    updated = [candidate if item is row else item for item in rows]
    if row is None:
        updated.append(candidate)
    return updated, candidate if action != "reauthorize" else None
