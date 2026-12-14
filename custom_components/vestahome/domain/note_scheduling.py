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
)
from .history import identity
from .message import NoteMessage
from .publication_content import PublicationContentError, decode
from .scheduling import (
    LIMIT,
    REPEAT,
    ScheduleError,
    allocate_due_slot,
    dispatch_is_quiet,
    dispatch_miss,
    due_slots,
    future_instant,
    instant,
    is_quiet,
    local_time,
    recurrence_settlement,
    resume_local,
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
    optional = {"ownership", "quiet_blocked", "board_saver"}
    if metadata:
        optional.add("approval_fingerprint")
    if (
        type(row) is not dict
        or set(row) - optional
        not in (
            fields,
            fields | {"series", "clock_gap"},
            fields | {"series", "clock_gap", "schedule_conflict"},
        )
        or row["target_id"] != VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        or row["state"] not in ("active", "paused", "missed")
        or row["repeat"] not in REPEAT
    ):
        raise ScheduleError("invalid_note_schedule")
    identity(row["id"])
    if "quiet_blocked" in row and (row["quiet_blocked"] is not True or row["state"] != "missed"):
        raise ScheduleError("invalid_note_schedule")
    if "ownership" in row:
        validate_ownership(row["ownership"])
    if "board_saver" in row:
        validate_schedule_saver(row["board_saver"])
    if "series" in row:
        series = row["series"]
        conflict = row.get("schedule_conflict", False)
        if (
            type(row["clock_gap"]) is not bool
            or type(conflict) is not bool
            or ((row["clock_gap"] or conflict) and row["state"] != "missed")
            or (row["clock_gap"] and conflict)
            or (
                series is not None
                and (series == row["id"] or row["state"] != "missed" or row["repeat"] != "once")
            )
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
        validate(row, metadata=metadata)
    missed = sum(row["state"] == "missed" for row in rows)
    if (
        len({row["id"] for row in rows}) != len(rows)
        or missed > LIMIT
        or len(rows) - missed > LIMIT
        or (not visible and any(row["state"] == "active" for row in rows))
    ):
        raise ScheduleError("invalid_note_schedule")
    return rows


def future(local, timezone, now):
    if future_instant(local, timezone, now) is None:
        raise ScheduleError("note_schedule_future_required")
    return local


def conflicts(candidate, rows):
    if candidate["state"] != "active":
        return False
    when = instant(candidate["local"], candidate["zone"])
    return when is not None and any(
        row["state"] == "active" and instant(row["local"], row["zone"]) == when for row in rows
    )


def resume(row, replacement, now):
    if row["state"] != "paused":
        raise ScheduleError("note_schedule_not_paused")
    if row["repeat"] != "once" and replacement is not None:
        raise ScheduleError("invalid_note_schedule")
    local = resume_local(row, replacement, now)
    if local is None:
        raise ScheduleError("note_schedule_future_required")
    return row | {"local": local, "state": "active"}


def settle(
    rows,
    frame,
    now,
    started,
    *,
    published=None,
    candidates=None,
    rotation_reservations=(),
    quiet=None,
):
    """Settle due occurrences into the virtual frame, with no external send."""
    selected = rows if candidates is None else (row for row in rows if row["id"] in candidates)
    slots = due_slots(selected, now, lambda row: row["target_id"])
    due = []
    for (_, when), group in sorted(
        slots.items(), key=lambda pair: (pair[0][1] is None, pair[0][1])
    ):
        ordered, admits_winner = allocate_due_slot(
            group, when, now, started=started, reserved=when in rotation_reservations
        )
        due.extend((row, when, index == 0 and admits_winner) for index, row in enumerate(ordered))
    settled = {row["id"] for row, _, _ in due}
    changed = [row for row in rows if row["id"] not in settled]
    for row, when, delivered in due:
        quiet_blocked = (
            delivered and dispatch_is_quiet(quiet, now, row["zone"], due=when) and not approved(row)
        )
        collision = not delivered and dispatch_miss(when, now, started=started) is None
        delivered = delivered and not quiet_blocked
        if delivered:
            frame = board_frame(row)
            if published is not None:
                published.append((row, frame))
        if row["repeat"] == "once":
            if not delivered:
                changed.append(
                    row
                    | {
                        "state": "missed",
                        "series": None,
                        "clock_gap": when is None,
                        "schedule_conflict": collision,
                        **({"quiet_blocked": True} if quiet_blocked else {}),
                    }
                )
            continue
        upcoming, elapsed = recurrence_settlement(row, now, delivered=delivered)
        if upcoming is not None:
            changed.append(row | {"local": upcoming})
        changed.extend(_missed_occurrences(row, collision, elapsed, quiet_blocked))
    retain_missed(changed)
    return frame, sorted(changed, key=lambda item: (item["local"], item["id"]))


def _missed_occurrences(row, collision, elapsed, quiet_blocked=False):
    return [
        row
        | {
            "id": str(uuid4()),
            "local": local,
            "repeat": "once",
            "state": "missed",
            "series": row["id"],
            "clock_gap": instant(local, row["zone"]) is None,
            "schedule_conflict": collision and local == row["local"],
            **({"quiet_blocked": True} if quiet_blocked and local == row["local"] else {}),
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
            or set(row) != {"id", "actor", "outcome", "committed_revision"}
            or row["outcome"] != "committed"
        ):
            raise ValueError("Invalid Note schedule receipt.")
        actor, request_id, settled = row["actor"], identity(row["id"]), row["committed_revision"]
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
