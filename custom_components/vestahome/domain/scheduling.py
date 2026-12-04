"""Standalone HA clock/recurrence policies; no HA, provider, SQL or native codes."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .library import LibraryError
from .publication_content import decode
from .rotations import BoardRotation

LIMIT = 100
REPEAT = ("once", "daily", "weekly")
DISPATCH_GRACE = timedelta(minutes=1)


def collision_priority(entry):
    """Give a one-time occurrence priority, then compare stable schedule identities."""
    return entry["repeat"] != "once", entry["id"]


class ScheduleError(LibraryError):
    """Content-free schedule refusal; never includes a board or endpoint."""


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


def definition(value, *, allow_empty=False, allow_pruned=False, allow_ineligible=False):
    if type(value) is not dict or set(value) != {
        "target_id",
        "local",
        "repeat",
        "message",
        "options",
    }:
        raise ScheduleError("invalid_schedule")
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
    from ..errors import InvalidTransition
    from ..transition_options import validate_transition

    try:
        content = decode(value["message"])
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
        validate_transition(**value["options"])
    except ValueError, TypeError, InvalidTransition:
        raise ScheduleError("invalid_schedule") from None
    return value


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


def resume_local(item, replacement, now):
    """Select a future occurrence for explicit Resume, preserving recurring clocks."""
    if item["repeat"] == "once":
        local = replacement if replacement is not None else item["local"]
        when = instant(local, item["zone"])
        return local if when is not None and when > now else None
    if replacement is not None:
        return None
    when = instant(item["local"], item["zone"])
    return item["local"] if when is not None and when > now else next_occurrence(item, now)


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
