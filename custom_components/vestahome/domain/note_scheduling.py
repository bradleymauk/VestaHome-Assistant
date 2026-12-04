"""Typed virtual Note occurrences and their wall-clock policy."""

from datetime import timedelta
from uuid import uuid4

from .history import identity
from .message import NoteMessage
from .scheduling import (
    DISPATCH_GRACE,
    LIMIT,
    REPEAT,
    ScheduleError,
    collision_priority,
    instant,
    local_time,
    missed_locals,
    next_occurrence,
    resume_local,
    retain_missed,
    zone,
)

FIELDS = {"id", "target", "product", "local", "repeat", "zone", "state", "frame"}


def validate(row, target):
    """Load only complete, product-bound Note occurrences."""
    if (
        type(row) is not dict
        or set(row)
        not in (
            FIELDS,
            FIELDS | {"series", "clock_gap"},
            FIELDS | {"series", "clock_gap", "schedule_conflict"},
        )
        or row["target"] != target
        or row["product"] != "Note"
        or row["state"] not in ("active", "paused", "missed")
        or row["repeat"] not in REPEAT
    ):
        raise ScheduleError("invalid_note_schedule")
    identity(row["id"])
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
    NoteMessage.from_data(row["frame"])
    return row


def validate_rows(rows, target, visible):
    if type(rows) is not list or len(rows) > 2 * LIMIT:
        raise ScheduleError("invalid_note_schedule")
    for row in rows:
        validate(row, target)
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
    when = instant(local, timezone)
    if when is None or when <= now:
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


def settle(rows, frame, now, started, *, published=None):
    """Settle due occurrences into the virtual frame, with no external send."""
    changed = [row for row in rows if row["state"] != "active"]
    active = [(row, instant(row["local"], row["zone"])) for row in rows if row["state"] == "active"]
    active.sort(key=lambda pair: (pair[1] is None, pair[1], *collision_priority(pair[0])))
    claimed = set()
    for row, when in active:
        if when is None:
            due = local_time(row["local"]) <= now.astimezone(zone(row["zone"])).replace(tzinfo=None)
        else:
            due = when <= now
        if not due:
            changed.append(row)
            continue
        eligible = (
            when is not None
            and (started is None or when >= started)
            and now - when <= DISPATCH_GRACE
        )
        delivered = eligible and when not in claimed
        if delivered:
            claimed.add(when)
            frame = NoteMessage.from_data(row["frame"])
            if published is not None:
                published.append(frame)
        if row["repeat"] == "once":
            if not delivered:
                changed.append(
                    row
                    | {
                        "state": "missed",
                        "series": None,
                        "clock_gap": when is None,
                        "schedule_conflict": eligible,
                    }
                )
            continue
        upcoming = next_occurrence(row, now)
        if upcoming is not None:
            changed.append(row | {"local": upcoming})
        changed.extend(
            _missed_occurrences(row, delivered, eligible and not delivered, upcoming, now)
        )
    retain_missed(changed)
    return frame, sorted(changed, key=lambda item: (item["local"], item["id"]))


def _missed_occurrences(row, delivered, collision, upcoming, now):
    interval = timedelta(days=1 if row["repeat"] == "daily" else 7)
    local_now = now.astimezone(zone(row["zone"])).replace(tzinfo=None)
    if upcoming is not None and (last := local_time(upcoming) - interval) > local_now:
        # The first instant of a repeated clock time can already have passed.
        now = instant(last.isoformat(timespec="minutes"), row["zone"]) or now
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
        }
        for local in missed_locals(row, now)
        if not delivered or local != row["local"]
    ]
