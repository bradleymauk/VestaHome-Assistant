"""Standalone HA clock/recurrence policies; no HA, provider, SQL or native codes."""

import json
import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .library import LibraryError
from .publication_content import decode
from .rotations import BoardRotation
from .saved_rotation import _timestamp

LIMIT = 100
REPEAT = ("once", "daily", "weekly")
DISPATCH_GRACE = timedelta(minutes=1)


def collision_priority(entry):
    """Give a one-time occurrence priority, then compare stable schedule identities."""
    return entry["repeat"] != "once", entry["id"]


class ScheduleError(LibraryError):
    """Content-free schedule refusal; never includes a board or endpoint."""


def definition_payload(fields):
    """Canonical content identity independent of timing, options ordering, and row metadata."""
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), allow_nan=False)


def validate_schedule_saver(saver):
    """Validate the frozen saver evidence carried by a scheduled frame."""
    if (
        type(saver) not in (tuple, list)
        or len(saver) != 2
        or type(saver[0]) is not str
        or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", saver[0]) is None
    ):
        raise ScheduleError("invalid_schedule_store")
    _timestamp(saver[1])


def zone(name):
    if name == "UTC":
        return UTC
    if type(name) is not str or not 1 <= len(name) <= 80:
        raise ScheduleError("invalid_schedule")
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        raise ScheduleError("invalid_schedule_zone") from None


def local_time(value):
    try:
        if type(value) is not str or len(value) != 16:
            raise ValueError()
        result = datetime.fromisoformat(value)
        if result.tzinfo is not None or result.isoformat(timespec="minutes") != value:
            raise ValueError()
        return result
    except ValueError:
        raise ScheduleError("invalid_schedule_time") from None


def instant(local, timezone):
    """Choose the first fall-clock instant; reject a nonexistent spring clock."""
    value = local_time(local).replace(tzinfo=zone(timezone), fold=0)
    if value.astimezone(UTC).astimezone(value.tzinfo).replace(tzinfo=None) != local_time(local):
        return None
    return value.astimezone(UTC)


def validate_timing(value):
    target = value["target_id"]
    if (
        type(target) is not str
        or not 1 <= len(target) <= 64
        or any(not (c.isascii() and (c.isalnum() or c in "_-")) for c in target)
    ):
        raise ScheduleError("invalid_schedule")
    local_time(value["local"])
    if value["repeat"] not in REPEAT:
        raise ScheduleError("invalid_schedule")


def definition(
    value, *, allow_empty=False, allow_pruned=False, allow_ineligible=False, note_board=False
):
    content = definition_content(
        value,
        allow_empty=allow_empty,
        allow_pruned=allow_pruned,
        allow_ineligible=allow_ineligible,
        note_board=note_board,
    )
    return value | {"message": content.to_data()} if note_board else value


def definition_content(
    value, *, allow_empty=False, allow_pruned=False, allow_ineligible=False, note_board=False
):
    """Return the validated content for target admission without decoding it again."""
    if type(value) is not dict or set(value) != {
        "target_id",
        "local",
        "repeat",
        "message",
        "options",
    }:
        raise ScheduleError("invalid_schedule")
    validate_timing(value)
    target = value["target_id"]
    from ..errors import InvalidTransition
    from ..transition_options import validate_note_transition, validate_transition
    from .assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID

    if note_board:
        from .message import NoteMessage

        if target != VIRTUAL_NOTE_PLAYBACK_TARGET_ID or value["options"] != {}:
            raise ScheduleError("invalid_schedule")
        try:
            return NoteMessage.from_data(value["message"])
        except ValueError, TypeError:
            raise ScheduleError("invalid_schedule") from None

    try:
        from .message import NoteMessage

        content = decode(value["message"])

        if target == VIRTUAL_NOTE_PLAYBACK_TARGET_ID and (
            type(content) is not BoardRotation or content.product != "Note"
        ):
            raise ValueError()
        if type(content) is BoardRotation and (
            not (content.has_content if allow_pruned else content.has_required_occurrences)
            and not allow_empty
            or value["options"]
        ):
            raise ValueError()
        if (
            type(content) is BoardRotation
            and not (allow_pruned or allow_ineligible)
            and not content.sources_eligible
        ):
            raise ValueError()
        if type(value["options"]) is not dict or set(value["options"]) - {
            "strategy",
            "step_size",
            "step_interval_ms",
        }:
            raise ValueError()
        validator = (
            validate_note_transition if type(content) is NoteMessage else validate_transition
        )
        validator(**value["options"])
    except ValueError, TypeError, InvalidTransition:
        raise ScheduleError("invalid_schedule") from None
    return content


def _due_slots(entries, now):
    """Group active occurrences by target and resolved instant in ledger order."""
    slots = {}
    for entry in entries:
        if entry["state"] != "active":
            continue
        when = instant(entry["local"], entry["zone"])
        if when is None:
            current = now.astimezone(zone(entry["zone"])).replace(tzinfo=None)
            if local_time(entry["local"]) > current:
                continue
        elif when > now:
            continue
        key = (entry["target_id"], when) if when is not None else (entry["id"], None)
        slots.setdefault(key, []).append(entry)
    return slots


def dispatch_miss(due, now, *, started=None):
    """Classify a due clock before a device or virtual frame can be touched."""
    if due is None:
        return "invalid_local_time"
    if started is not None and due < started:
        return "startup_overdue"
    return "late" if now - due > DISPATCH_GRACE else None


def plan_due_slots(entries, observed, clock, *, started=None):
    """Yield due occurrence decisions, with collision losers before delivery."""
    slots = _due_slots(entries, observed).items()
    for (_, due), rows in sorted(slots, key=lambda pair: (pair[0][1] is None, pair[0][1])):
        now = clock()
        # Neither a delayed review nor a backward adjustment can reopen a
        # deadline that had already expired at the shared observation.
        miss = dispatch_miss(due, max(observed, now), started=started)
        if miss is None and now < due:
            continue
        if miss is not None:
            yield tuple((row, due, miss) for row in rows)
            continue
        winner, *losers = sorted(rows, key=collision_priority)
        yield (*((row, due, "schedule_conflict") for row in losers), (winner, due, None))


def retain_missed(entries):
    """Apply the same bounded retention to clock outcomes and source retirement."""
    missed = sorted(
        (row for row in entries if row["state"] in ("missed", "uncertain")),
        key=lambda row: (local_time(row["local"]), row["id"]),
    )
    for old in missed[:-LIMIT]:
        entries.remove(old)


def next_local(item, now):
    """Return the next future occurrence, or None when the finite calendar ends."""
    if item["repeat"] == "once":
        return None
    days = 1 if item["repeat"] == "daily" else 7
    previous = local_time(item["local"])
    today = now.astimezone(zone(item["zone"])).replace(tzinfo=None)
    count = max(1, (today.date() - previous.date()).days // days)
    try:
        candidate = previous + timedelta(days=days * count)
        while candidate <= today:
            candidate += timedelta(days=days)
    except OverflowError:
        # Exhaustion uses normal terminal completion: publish removes the job;
        # failed/unknown delivery retains a resolvable missed/uncertain entry.
        return None
    return candidate.isoformat(timespec="minutes")


def next_occurrence(item, now):
    """Advance beyond an elapsed first instant in the repeated fall clock."""
    candidate = next_local(item, now)
    if candidate is not None:
        when = instant(candidate, item["zone"])
        if when is not None and when <= now:
            return next_local(item | {"local": candidate}, now)
    return candidate


def future_instant(local, timezone, now):
    """Resolve a wall-clock minute only when its first instant is still future."""
    when = instant(local, timezone)
    return when if when is not None and when > now else None


def require_reviewed_zone(entry, timezone):
    """A zone change needs explicit wall-clock review, even for controller schedules."""
    if entry["zone"] != timezone:
        raise ScheduleError("schedule_zone_review_required")


def resume_local(item, replacement, now):
    """Select a future occurrence for explicit Resume, preserving recurring clocks."""
    if item["repeat"] == "once":
        local = replacement if replacement is not None else item["local"]
        return local if future_instant(local, item["zone"], now) is not None else None
    if replacement is not None:
        return None
    if future_instant(item["local"], item["zone"], now) is not None:
        return item["local"]
    return next_occurrence(item, now)


def reservation_transition(previous, local, timezone, now, *, resume=False, prefix=""):
    """Resolve clock and lifecycle together before either ledger adds its revision."""
    if resume:
        if previous["state"] != "paused":
            raise ScheduleError("note_schedule_not_paused" if prefix else "stale_schedules")
        if previous["repeat"] != "once" and local is not None and prefix:
            raise ScheduleError("invalid_note_schedule")
        local = resume_local(previous, local, now)
    else:
        if previous is not None and not can_edit_occurrence(previous):
            raise ScheduleError("invalid_schedule_edit")
        if future_instant(local, timezone, now) is None:
            local = None
    if local is None:
        raise ScheduleError(prefix + "schedule_future_required")
    paused = previous is not None and previous["state"] == "paused" and not resume
    return dict(local=local, state="paused" if paused else "active")


def reserves_instant(row, when):
    return row["state"] in ("active", "claimed") and instant(row["local"], row["zone"]) == when


def demand_reservation(candidate, rows, adjacent=(), *, prefix=""):
    """Capacity belongs to a ledger partition. Active occupancy spans the target."""
    others = [row for row in rows if row["id"] != candidate["id"]]
    if candidate["state"] == "active":
        when = instant(candidate["local"], candidate["zone"])
        if when is not None and any(
            row["target_id"] == candidate["target_id"] and reserves_instant(row, when)
            for row in (*others, *adjacent)
        ):
            raise ScheduleError(prefix + "schedule_conflict")
    if sum(row["state"] in ("active", "paused", "claimed") for row in others) >= LIMIT:
        raise ScheduleError("schedule_limit")


def pause_active(rows, matches):
    """Pause only selected active work; leave claimed and terminal evidence intact."""
    return [
        row | {"state": "paused"} if row["state"] == "active" and matches(row) else row
        for row in rows
    ]


def missed_locals(item, now):
    """Bound catch-up by retained occurrences, never by years spent offline."""
    previous = local_time(item["local"])
    days = 1 if item["repeat"] == "daily" else 7
    local_now = now.astimezone(zone(item["zone"])).replace(tzinfo=None)
    last = max(0, int((local_now - previous).total_seconds() // (days * 86400)))
    return [
        (previous + timedelta(days=days * index)).isoformat(timespec="minutes")
        for index in range(max(0, last - LIMIT + 1), last + 1)
    ]


def require_dispatchable(row, *, manual):
    """Publish Now is separate from editing, including for a missed series snapshot."""
    if row["state"] not in (("active", "missed", "uncertain") if manual else ("active",)):
        raise ScheduleError("stale_schedules")
    if row.get("reason") in {"rotation_empty", "rotation_minimum", "rotation_source"}:
        raise ScheduleError(row["reason"])


def can_edit_occurrence(row):
    """Recurring missed rows record the past. Only their live series can be edited."""
    series = row.get("series_id", row.get("series"))
    return row["state"] != "claimed" and (
        row["state"] != "missed" or series is None or series == row["id"]
    )


def elapsed_reason(item, local, outcome):
    """Preserve the reviewed reason only for its own occurrence."""
    if local == item["local"]:
        return outcome
    if instant(local, item["zone"]) is None:
        return "invalid_local_time"
    return "late" if outcome == "published" else "startup_overdue"


def recurrence_settlement(item, now, *, delivered):
    """Calculate the next wall clock and bounded elapsed clocks for either product."""
    upcoming = next_occurrence(item, now)
    if item["repeat"] == "once":
        return upcoming, ()
    days = 1 if item["repeat"] == "daily" else 7
    local_now = now.astimezone(zone(item["zone"])).replace(tzinfo=None)
    if upcoming is not None and (last := local_time(upcoming) - timedelta(days=days)) > local_now:
        # The first instant of a repeated clock can elapse before wall time catches up.
        now = instant(last.isoformat(timespec="minutes"), item["zone"]) or now
    elapsed = missed_locals(item, now)
    return upcoming, [local for local in elapsed if not delivered or local != item["local"]]


def settle_occurrence(row, outcome, now):
    """Return the replacement and missed snapshots for either journal.

    A claimed occurrence carries its own revision. The Current journal uses
    a single revision for all rows and stores the series only on snapshots.
    """
    claimed = "claim" in row
    delivered = outcome == "published"
    future, elapsed = recurrence_settlement(row, now, delivered=delivered)

    def missed(local, original):
        reason = elapsed_reason(row, local, outcome)
        item = row | {"local": local, "state": "missed", "reason": reason, "repeat": "once"}
        if not original:
            item["id"] = str(uuid4())
        if claimed:
            item["claim"] = None
            if not original:
                item["revision"] = 1
            if reason in ("delivery_uncertain", "interrupted"):
                item["state"] = "uncertain"
        else:
            item["series"] = None if original else row["id"]
        return item

    snapshots = [
        missed(local, False) for local in elapsed if future is not None or local != row["local"]
    ]
    if future is None:
        return None if delivered else missed(row["local"], True), snapshots
    active = row | {"local": future}
    if claimed:
        active.update(state="active", reason="", claim=None, revision=row["revision"] + 1)
    return active, snapshots


def quiet_policy(value):
    if (
        type(value) is not dict
        or set(value) != {"enabled", "periods"}
        or type(value["enabled"]) is not bool
    ):
        raise ScheduleError("invalid_quiet_hours")
    periods = value["periods"]
    if type(periods) is not list or len(periods) != 7:
        raise ScheduleError("invalid_quiet_hours")
    for period in periods:
        if (
            type(period) is not dict
            or set(period) != {"enabled", "start", "end"}
            or type(period["enabled"]) is not bool
        ):
            raise ScheduleError("invalid_quiet_hours")
        for key in ("start", "end"):
            text = period[key]
            if type(text) is not str or len(text) != 5:
                raise ScheduleError("invalid_quiet_hours")
            try:
                parsed = datetime.strptime(text, "%H:%M")
                if parsed.strftime("%H:%M") != text:
                    raise ValueError()
            except ValueError:
                raise ScheduleError("invalid_quiet_hours") from None
        if period["enabled"] and period["start"] == period["end"]:
            raise ScheduleError("invalid_quiet_hours")
    return value


def is_quiet(policy, when, timezone):
    if not policy["enabled"]:
        return False
    local = when.astimezone(zone(timezone))
    clock = local.strftime("%H:%M")
    current, previous = (
        policy["periods"][local.weekday()],
        policy["periods"][(local.weekday() - 1) % 7],
    )
    return bool(
        current["enabled"]
        and (
            current["start"] <= clock < current["end"]
            if current["start"] < current["end"]
            else clock >= current["start"]
        )
        or previous["enabled"]
        and previous["end"] < previous["start"]
        and clock < previous["end"]
    )


def dispatch_is_quiet(policy, now, timezone, *, due=None):
    """Check the delivery clock and, for scheduled work, the original due clock."""
    return policy is not None and (
        is_quiet(policy, now, timezone) or due is not None and is_quiet(policy, due, timezone)
    )


def default_quiet():
    return {
        "enabled": False,
        "periods": [
            {
                "enabled": True,
                "start": "22:00" if day in (4, 5) else "20:30",
                "end": "09:00" if day in (4, 5) else "07:00",
            }
            for day in range(7)
        ],
    }
