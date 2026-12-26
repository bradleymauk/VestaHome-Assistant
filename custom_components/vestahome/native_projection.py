"""Content-free native HA projections; no device I/O or execution authority."""

from datetime import timedelta

from .domain.scheduling import instant, local_time

MAX_OCCURRENCES = 40000


def schedule_occurrences(entries, targets, start, end):
    """Project queued time slots, preserving local recurrence/DST policy.

    Native calendars describe instants as one-minute events, not estimated
    physical animation duration. They never create, claim or execute a job.
    """
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise ValueError("Invalid calendar interval.")
    if end - start > timedelta(days=366):
        raise ValueError("Calendar intervals are limited to 366 days.")
    rows = []
    for entry in entries:
        if entry["target_id"] not in targets or entry["state"] != "active":
            continue
        local = local_time(entry["local"])
        private = entry.get("private", entry.get("ownership", {}).get("private", False))
        days = {"daily": 1, "weekly": 7}.get(entry["repeat"])
        if days:
            # Jump near the requested interval before iterating; never walk
            # years of recurrence or manufacture skipped/missed occurrences.
            from .domain.scheduling import zone

            distance = (start.astimezone(zone(entry["zone"])).date() - local.date()).days
            local += timedelta(days=max(0, distance // days - 1) * days)
        while True:
            due = instant(local.isoformat(timespec="minutes"), entry["zone"])
            if due is not None and due >= end:
                break
            if due is not None and due + timedelta(minutes=1) > start:
                rows.append(
                    dict(
                        uid=entry["id"] + ":" + due.isoformat(),
                        start=due,
                        end=due + timedelta(minutes=1),
                        target=targets[entry["target_id"]],
                        private=private,
                        author=None if private else entry.get("author"),
                        repeat=entry["repeat"],
                        publication_type=None if private else entry.get("publication_type"),
                    )
                )
                if len(rows) > MAX_OCCURRENCES:
                    raise ValueError("Too many calendar occurrences.")
            if days is None:
                break
            try:
                local += timedelta(days=days)
            except OverflowError:
                break
    return sorted(rows, key=lambda row: (row["start"], row["uid"]))


def next_scheduled_publication(rows, targets, entry_id, now):
    return min(
        (
            due
            for row in rows
            if targets.get(row["target_id"]) == entry_id
            and row["state"] == "active"
            and (due := instant(row["local"], row["zone"])) is not None
            and due >= now
        ),
        default=None,
    )


def schedule_statuses(rows, targets, now):
    """Project next time, all-paused evidence and a retained active calendar minute."""
    result = {}
    for row in rows:
        native = targets.get(row["target_id"])
        if native is None or row["state"] == "missed":
            continue
        if row["state"] == "paused":
            result.setdefault(native, (None, True, None))
            continue
        # A claim, an uncertain outcome or an overdue active occurrence is
        # neither a future time nor evidence that all schedules are paused.
        next_due, _, current_start = result.get(native, (None, False, None))
        if row["state"] == "active":
            due = instant(row["local"], row["zone"])
            if due is not None:
                if due >= now and (next_due is None or due < next_due):
                    next_due = due
                # Only a retained event can describe its one-minute calendar
                # interval. Do not infer delivery from a past or missing row.
                if due <= now and now - due < timedelta(minutes=1):
                    current_start = due
        result[native] = (next_due, False, current_start)
    return result
