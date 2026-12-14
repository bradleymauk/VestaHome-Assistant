"""Connected ownership/approval metadata on the existing durable schedule ledger."""

import hashlib
import json
import re

from .assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .connected_access import Resource, evaluate, group_identity
from .history import NOTE_HISTORY_TARGET
from .scheduling import ScheduleError, instant, is_quiet, local_time, zone


def signature(entry):
    local = local_time(entry["local"])
    clock = entry["local"] if entry["repeat"] == "once" else local.strftime("%H:%M")
    if entry["repeat"] == "weekly":
        clock += ":" + str(local.weekday())
    target, message = entry["target_id"], entry["message"]
    if (
        target == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
        and isinstance(message, dict)
        and message.get("kind") == "board"
        and message.get("product") == "Note"
    ):
        # Preserve the signed approval identity of existing virtual Note Boards.
        # A Note Rotation has always signed its typed delivery target and content.
        target, message = NOTE_HISTORY_TARGET, message["frame"]
    fields = [target, entry["repeat"], message, entry["options"], entry["zone"]]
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


def validate_approval_fingerprint(owner, fingerprint):
    if (owner.get("approval") is None) != (fingerprint is None) or (
        fingerprint is not None
        and (type(fingerprint) is not str or re.fullmatch(r"[a-f0-9]{64}", fingerprint) is None)
    ):
        raise ScheduleError("invalid_schedule_store")


def validate_definition_id(value):
    if type(value) is not str or re.fullmatch(r"[a-f0-9]{64}", value) is None:
        raise ScheduleError("invalid_schedule_store")


def approved_metadata(entry):
    """Project approval from verified occurrence metadata, never for delivery admission."""
    approval = entry.get("ownership", {}).get("approval")
    return approval is not None and approval["definition"] == entry["approval_fingerprint"]


def can_retime(access, schedule):
    view = evaluate(access.principal, "View", schedule)
    if view == "Redacted":
        return access.actor.controller or access.principal.role == "Admin"
    return (
        access.actor.controller
        and view == "Allowed"
        and not schedule.private
        and schedule.owner is not None
    )


def schedule_permissions(principal, schedule, *, stored_private=None):
    """Project Schedule permissions for an authenticated principal and exact resource."""
    redacted = evaluate(principal, "View", schedule) != "Allowed"
    return dict(
        private=schedule.private if stored_private is None else stored_private,
        redacted=redacted,
        own_group=not redacted and schedule.owner == principal.group,
        can_edit=evaluate(principal, "EditSchedule", schedule) == "Allowed",
        can_cancel=evaluate(principal, "CancelSchedule", schedule) == "Allowed",
    )


def quiet_approval(access, entry, quiet, confirmed, *, resume=False):
    if approved(entry):
        return entry["ownership"]["approval"]
    due = instant(entry["local"], entry["zone"])
    if due is None or not is_quiet(quiet, due, entry["zone"]):
        return None
    if (
        resume
        or evaluate(access.principal, "ApproveQuietHoursOverride", Resource("SharedSettings"))
        != "ConfirmationRequired"
    ):
        raise ScheduleError("quiet_hours")
    if not confirmed:
        raise ScheduleError("connected_confirmation_required")
    return dict(definition=signature(entry), by=access.actor.digest.hex())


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


def project(access, entry, quiet, *, payload=False, profiles=None, metadata=False):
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
    schedule = resource(access, entry)
    permissions = schedule_permissions(
        access.principal, schedule, stored_private=entry["ownership"]["private"]
    )
    redacted = permissions["redacted"]
    due = instant(entry["local"], entry["zone"])
    row.update(
        **permissions,
        label="Private scheduled message" if redacted else "Scheduled message",
        creator_computer=None if redacted else entry["ownership"]["creator"],
        quiet_conflict=due is not None and is_quiet(quiet, due, entry["zone"]),
        quiet_approved=approved_metadata(entry) if metadata else approved(entry),
    )
    profile = (profiles or {}).get(schedule.owner, {}) if not redacted else {}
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
    if not redacted and (
        entry["content_kind"] == "rotation"
        if metadata
        else type(entry["message"]) is dict and entry["message"].get("kind") == "rotation"
    ):
        row["content_kind"] = "rotation"
    return row
