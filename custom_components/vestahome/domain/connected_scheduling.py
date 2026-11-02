"""Connected ownership/approval metadata on the existing durable schedule ledger."""

import hashlib
import json
import re

from .connected_access import Resource, evaluate, group_identity
from .scheduling import ScheduleError, is_quiet, local_time, zone


def signature(entry):
    local = local_time(entry["local"])
    clock = entry["local"] if entry["repeat"] == "once" else local.strftime("%H:%M")
    if entry["repeat"] == "weekly":
        clock += ":" + str(local.weekday())
    fields = [entry[key] for key in ("target_id", "repeat", "message", "options", "zone")]
    return hashlib.sha256(
        json.dumps([clock, *fields], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def validate_context(value):
    if (
        type(value) is not dict
        or set(value) != {"collection", "executor", "zone"}
        or not group_identity(value["collection"])
        or not group_identity(value["executor"])
    ):
        raise ScheduleError("invalid_schedule_store")
    zone(value["zone"])


def validate_participants(schedules, collection, settings, authority):
    """A backup may not omit or mix authority/settings required by its schedule ledger."""
    if settings is None or authority is None or schedules["connected"]["collection"] != collection:
        raise ScheduleError("connected_schedule_backup_mismatch")
    roles = json.loads(authority)
    from ..publication_author import ASSISTANT_ACTOR, assistant_group

    for entry in schedules["entries"]:
        owner = entry["ownership"]
        if (
            owner["group"] == str(assistant_group(collection))
            and owner["creator"] == ASSISTANT_ACTOR
            and owner["authorized_by"] is None
        ):
            continue
        if owner["group"] is not None and owner["group"] not in roles["groups"]:
            raise ScheduleError("connected_schedule_backup_mismatch")
        for name in ("creator", "authorized_by"):
            if owner[name] is not None and owner[name] not in roles["computers"]:
                raise ScheduleError("connected_schedule_backup_mismatch")


def validate_ownership(value):
    if (
        type(value) is not dict
        or set(value) != {"group", "creator", "authorized_by", "private", "approval"}
        or value["group"] is not None
        and not group_identity(value["group"])
        or type(value["private"]) is not bool
        or value["private"]
        and value["group"] is None
    ):
        raise ScheduleError("invalid_schedule_store")
    for key in ("creator", "authorized_by"):
        if value[key] is not None and (
            type(value[key]) is not str or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value[key]) is None
        ):
            raise ScheduleError("invalid_schedule_store")
    approval = value["approval"]
    if approval is not None and (
        type(approval) is not dict
        or set(approval) != {"definition", "by"}
        or any(
            type(part) is not str or re.fullmatch(r"[a-f0-9]{64}", part) is None
            for part in approval.values()
        )
    ):
        raise ScheduleError("invalid_schedule_store")


def resource(access, entry):
    owner = entry["ownership"]
    from ..publication_author import ASSISTANT_ACTOR

    # Only the authenticated controller can act as the fixed Assistant owner.
    # Wire/storage privacy remains private; linked users never inherit it.
    if access.actor.controller and owner["creator"] == ASSISTANT_ACTOR:
        return Resource("Schedule", None)
    return Resource("Schedule", access.owner(owner["group"]), owner["private"])


def require(access, action, entry):
    if evaluate(access.principal, action, resource(access, entry)) != "Allowed":
        raise ScheduleError("connected_unauthorized")


def approved(entry):
    value = entry.get("ownership", {}).get("approval")
    return value is not None and value["definition"] == signature(entry)


def quiet_from_shared(value):
    """Shared day zero is Sunday; Python weekday zero is Monday."""
    return dict(
        enabled=value["enabled"],
        periods=[
            dict(
                enabled=(day := value["days"][(weekday + 1) % 7])["enabled"],
                start=f"{day['start_minute'] // 60:02}:{day['start_minute'] % 60:02}",
                end=f"{day['end_minute'] // 60:02}:{day['end_minute'] % 60:02}",
            )
            for weekday in range(7)
        ],
    )


def project(access, entry, quiet, *, payload=False, profiles=None):
    from ..publication_author import ASSISTANT_ACTOR
    from .scheduling import instant

    row = {
        key: entry[key]
        for key in (
            "id",
            "revision",
            "series_id",
            "target_id",
            "local",
            "repeat",
            "zone",
            "state",
            "reason",
        )
    }
    decision = evaluate(access.principal, "View", resource(access, entry))
    redacted = decision != "Allowed"
    due = instant(entry["local"], entry["zone"])
    row.update(
        private=entry["ownership"]["private"],
        redacted=redacted,
        label="Private scheduled message" if redacted else "Scheduled message",
        creator_computer=None if redacted else entry["ownership"]["creator"],
        own_group=resource(access, entry).owner == access.principal.group,
        can_edit=evaluate(access.principal, "EditSchedule", resource(access, entry)) == "Allowed",
        can_cancel=evaluate(access.principal, "CancelSchedule", resource(access, entry))
        == "Allowed",
        quiet_conflict=due is not None and is_quiet(quiet, due, entry["zone"]),
        quiet_approved=approved(entry),
    )
    profile = (profiles or {}).get(resource(access, entry).owner, {}) if not redacted else {}
    row.update(
        author=(
            profile.get("name")
            or (
                "VestaHome Assistant"
                if entry["ownership"]["group"] is None
                or entry["ownership"]["creator"] == ASSISTANT_ACTOR
                else None
            )
        )
        if not redacted
        else None,
        author_accent=profile.get("accent"),
    )
    if redacted:
        row["reason"] = ""
    if payload and not redacted:
        row.update(message=entry["message"], options=entry["options"])
    if (
        not redacted
        and type(entry["message"]) is dict
        and entry["message"].get("kind") == "rotation"
    ):
        row["content_kind"] = "rotation"
    return row
