"""Typed virtual Note occurrences and their wall-clock policy."""

from uuid import uuid4

from .assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .connected_access import Principal, Resource
from .connected_scheduling import (
    approved,
    approved_metadata,
    can_retime,
    quiet_approval,
    schedule_permissions,
    validate_approval_fingerprint,
    validate_definition_id,
    validate_ownership,
    with_authorizer,
)
from .history import identity
from .message import NoteMessage
from .publication_content import PublicationContentError, decode
from .scheduling import (
    LIMIT,
    REPEAT,
    ScheduleError,
    elapsed_reason,
    instant,
    is_quiet,
    local_time,
    recurrence_settlement,
    retain_missed,
    validate_schedule_saver,
    zone,
)

FIELDS = {"id", "target_id", "local", "repeat", "zone", "state", "message", "options"}


def permissions(row, access):
    owner = row.get("ownership", {})
    group = owner.get("group")
    principal = Principal(None, controller=True) if access is None else access.principal
    resource = Resource(
        "Schedule", group if access is None else access.owner(group), owner.get("private", False)
    )
    return dict(
        **schedule_permissions(principal, resource),
        can_retime=access is not None and can_retime(access, resource),
    )


def board_frame(row):
    """Read a virtual Note Board through the shared typed publication decoder."""
    try:
        content = decode(row["message"])
    except PublicationContentError:
        raise ScheduleError("invalid_note_schedule") from None
    if type(content) is not NoteMessage or row["options"] != {}:
        raise ScheduleError("invalid_note_schedule")
    return content


def authorize_timing(row, access, quiet, confirmed, *, resume=False):
    owner = dict(group=None, creator=None, authorized_by=None, private=False, approval=None)
    owner.update(row.get("ownership", {}))
    if access is not None and access.actor.controller and "ownership" not in row:
        owner = with_authorizer(owner, access)
    entry = row | {"ownership": owner}
    owner["approval"] = quiet_approval(access, entry, quiet, confirmed, resume=resume)
    return entry


def quiet_status(row, quiet, *, metadata=False):
    due = instant(row["local"], row["zone"])
    return dict(
        quiet_conflict=due is not None and is_quiet(quiet, due, row["zone"]),
        quiet_approved=approved_metadata(row) if metadata else approved(row),
    )


def validate(row, *, metadata=False):
    """Load only complete, product-bound Note occurrences."""
    fields = (
        (FIELDS - {"message", "options"}) | {"definition_id", "content_kind"}
        if metadata
        else FIELDS
    )
    optional = {"ownership", "board_saver", "saved_board_id"}
    if metadata:
        optional.add("approval_fingerprint")
    if (
        type(row) is not dict
        or set(row) - optional
        != (fields | {"series", "reason"} if row.get("state") == "missed" else fields)
        or row["target_id"] != VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        or row["state"] not in ("active", "paused", "missed")
        or row["repeat"] not in REPEAT
    ):
        raise ScheduleError("invalid_note_schedule")
    identity(row["id"])
    if "ownership" in row:
        validate_ownership(row["ownership"])
    if "board_saver" in row:
        validate_schedule_saver(row["board_saver"])
    if "saved_board_id" in row:
        identity(row["saved_board_id"])
        if "board_saver" not in row:
            raise ScheduleError("invalid_note_schedule")
    if "series" in row:
        series = row["series"]
        if (
            row["reason"]
            not in (
                "startup_overdue",
                "late",
                "invalid_local_time",
                "schedule_conflict",
                "quiet_hours",
            )
            or row["repeat"] != "once"
            or series == row["id"]
        ):
            raise ScheduleError("invalid_note_schedule")
        if series is not None:
            identity(series)
    local_time(row["local"])
    zone(row["zone"])
    if metadata:
        if row["content_kind"] != "board":
            raise ScheduleError("invalid_note_schedule")
        validate_definition_id(row["definition_id"])
        validate_approval_fingerprint(row.get("ownership", {}), row.get("approval_fingerprint"))
    else:
        board_frame(row)
    return row


def validate_rows(rows, visible, *, metadata=False):
    if type(rows) is not list or len(rows) > 2 * LIMIT:
        raise ScheduleError("invalid_note_schedule")
    for row in rows:
        validate(row, metadata=metadata and type(row) is dict and "definition_id" in row)
    missed = sum(row["state"] == "missed" for row in rows)
    if (
        len({row["id"] for row in rows}) != len(rows)
        or missed > LIMIT
        or len(rows) - missed > LIMIT
        or (not visible and any(row["state"] == "active" for row in rows))
    ):
        raise ScheduleError("invalid_note_schedule")
    return rows


def settle(rows, frame, now, due):
    """Project admitted outcomes into the Note frame and occurrence representation."""
    published = []
    settled = {row["id"] for row, _, _ in due}
    changed = [row for row in rows if row["id"] not in settled]
    for row, _, miss in due:
        delivered = miss is None
        if delivered:
            frame = board_frame(row)
            published.append((row, frame))
        if row["repeat"] == "once":
            if not delivered:
                changed.append(row | {"state": "missed", "series": None, "reason": miss})
            continue
        upcoming, elapsed = recurrence_settlement(row, now, delivered=delivered)
        if upcoming is not None:
            changed.append(row | {"local": upcoming})
        changed.extend(_missed_occurrences(row, miss or "published", elapsed))
    retain_missed(changed)
    return frame, sorted(changed, key=lambda item: (item["local"], item["id"])), published


def _missed_occurrences(row, outcome, elapsed):
    return [
        row
        | {
            "id": str(uuid4()),
            "local": local,
            "repeat": "once",
            "state": "missed",
            "series": row["id"],
            "reason": elapsed_reason(row, local, outcome),
        }
        for local in elapsed
    ]


def validate_receipts(receipts, revision):
    if type(receipts) is not list or len(receipts) > 256:
        raise ValueError("Invalid Note schedule receipts.")
    seen = set()
    previous_revision = 0
    for row in receipts:
        if (
            type(row) is not dict
            or set(row) - {"reauthorized"} != {"id", "actor", "outcome", "committed_revision"}
            or row["outcome"] != "committed"
        ):
            raise ValueError("Invalid Note schedule receipt.")
        actor, request_id, settled = row["actor"], identity(row["id"]), row["committed_revision"]
        if "reauthorized" in row:
            identity(row["reauthorized"])
        if (
            type(actor) is not str
            or len(actor) != 64
            or any(bit not in "0123456789abcdef" for bit in actor)
            or type(settled) is not int
            or not previous_revision < settled <= revision
            or (actor, request_id) in seen
        ):
            raise ValueError("Invalid Note schedule receipt.")
        seen.add((actor, request_id))
        previous_revision = settled
