"""Metadata-only device Activity; never an authority, send or recovery owner."""

import asyncio
import hashlib
import json
import re
from contextvars import ContextVar

EVENT = "vestahome_activity"
OPTION = "activity_preferences"
NOTE_OPTION = "note_activity_preferences"
SOURCE = ContextVar("vestahome_activity_source", default=None)
CONTEXT = ContextVar("vestahome_activity_context", default=None)
PUBLICATION_SOURCES = ("manual", "schedule", "script", "rotation")
DEFAULTS = dict.fromkeys(
    (
        "publication",
        "observation",
        "blocked",
        "delivery_problem",
        "script_requested",
        "script_problem",
        "rotation",
        "schedule",
        "connection",
    ),
    True,
)
DEFAULTS["rotation_member"] = False
KINDS = {
    "published": ("publication", "Board published"),
    "rotation_member": ("rotation_member", "Rotation member publication accepted"),
    "observed": ("observation", "Board change detected during refresh; publisher unknown"),
    "blocked": ("blocked", "Publication blocked by current policy"),
    "failed": ("delivery_problem", "Board rejected publication"),
    "uncertain": (
        "delivery_problem",
        "Publication delivery is uncertain; not retried automatically",
    ),
    "script_requested": ("script_requested", "Script started after Publish"),
    "script_failed": (
        "script_problem",
        "Attached script request failed; board publication is unchanged",
    ),
    "script_uncertain": (
        "script_problem",
        "Attached script request is uncertain; not retried automatically",
    ),
    "script_capacity": (
        "script_problem",
        "Attached script skipped because its resource limit was reached",
    ),
    "rotation_started": ("rotation", "Rotation started"),
    "rotation_completed": ("rotation", "Rotation completed"),
    "rotation_replaced": ("rotation", "Rotation stopped by a replacement publication"),
    "rotation_interrupted": ("rotation", "Rotation interrupted"),
    "rotation_uncertain": ("rotation", "Rotation interrupted with uncertain delivery"),
    "rotation_empty": ("rotation", "Rotation stopped because no eligible members remain"),
    "rotation_blocked": ("rotation", "Rotation stopped by current policy"),
    "schedule_skipped": ("schedule", "Scheduled publication missed or skipped"),
    "connection_lost": ("connection", "Connection lost"),
    "connection_restored": ("connection", "Connection restored"),
}
REASONS = {
    "quiet_hours": "quiet hours",
    "late": "late",
    "startup_overdue": "overdue at startup",
    "invalid_local_time": "invalid local time",
    "target_unavailable": "target unavailable",
    "busy": "board busy",
    "blocked": "current policy",
    "rotation_conflict": "rotation conflict",
    "schedule_conflict": "schedule conflict",
    "rotation_empty": "rotation empty",
    "rotation_minimum": "too few rotation members",
    "rotation_source": "rotation source unavailable",
    "failed": "publication failed",
    "interrupted": "interrupted",
}

ICONS = {
    "publication": "mdi:send-check",
    "observation": "mdi:eye-outline",
    "blocked": "mdi:shield-alert-outline",
    "delivery_problem": "mdi:alert-circle-outline",
    "script_requested": "mdi:script-text-play-outline",
    "script_problem": "mdi:script-text-outline",
    "rotation": "mdi:autorenew",
    "rotation_member": "mdi:playlist-play",
    "schedule": "mdi:calendar-alert",
    "connection": "mdi:lan-connect",
}


def script_identity(value):
    return type(value) is str and len(value) <= 255 and re.fullmatch(r"script\.[a-z0-9_]+", value)


def label(value):
    """Bound native display metadata; never accept formatting or arbitrary event data."""
    return value.strip()[:256] if type(value) is str and value.isprintable() else None


def begin_request(connection, message):
    # HA creates this context from its authenticated user, not browser-supplied IDs.
    try:
        factory = getattr(connection, "context", None)
        context = factory(message) if callable(factory) else None
    except Exception:
        context = None
    return CONTEXT.set(context), SOURCE.set("manual")


def end_request(tokens):
    CONTEXT.reset(tokens[0])
    SOURCE.reset(tokens[1])


def preferences(entry, option=OPTION):
    value = entry.options.get(option)
    if value is None:
        return dict(DEFAULTS)
    if (
        type(value) is not dict
        or set(value) != set(DEFAULTS)
        or any(type(item) is not bool for item in value.values())
    ):
        raise ValueError("Invalid Activity preferences.")
    return dict(value)


def baseline(entry, option=OPTION):
    return hashlib.sha256(
        json.dumps(entry.options.get(option), sort_keys=True).encode()
    ).hexdigest()


def device_for(hass, target_id, entry_id):
    from homeassistant.helpers import device_registry

    return device_registry.async_get(hass).async_get_device_by_identifier(
        ("vestahome", target_id), entry_id
    )


def entity_for(hass, entry_id, *, note=False):
    """Use the native registry identity, including owner renames; never guess IDs."""
    try:
        from homeassistant.helpers import entity_registry

        registry = entity_registry.async_get(hass)
        unique_id = f"{entry_id}_note_activity" if note else f"{entry_id}_activity"
        identity = registry.async_get_entity_id("sensor", "vestahome", unique_id)
        row = registry.async_get(identity) if identity else None
        if row is not None and row.config_entry_id == entry_id and row.disabled_by is None:
            return identity
    except Exception:
        # Recorder association is best effort, just like device Activity itself.
        pass
    return None


def note_activity_entry(hass):
    from .const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID

    return next(
        (
            entry
            for entry in hass.config_entries.async_entries("vestahome")
            if getattr(entry, "unique_id", None) == PLAYGROUND_UNIQUE_ID
            and entry.data.get(CONF_PLAYGROUND) is True
        ),
        None,
    )


def update_note_publication_status(hass, entry):
    status = (
        getattr(hass, "data", {}).get("vestahome_native_status", {}).get((entry.entry_id, "Note"))
    )
    if status is not None:
        status.note_publication()


def activity_entry(hass, target_id, *, note):
    """Only the virtual Note sibling uses a different registry owner and target."""
    if note:
        from .domain.history import NOTE_HISTORY_TARGET

        return note_activity_entry(hass) if target_id == NOTE_HISTORY_TARGET else None
    return hass.config_entries.async_get_entry(target_id)


def recording_enabled(entry, kind, *, note):
    return (
        entry is not None
        and entry.domain == "vestahome"
        and preferences(entry, NOTE_OPTION if note else OPTION)[KINDS[kind][0]]
    )


def deliver_publication(hass, event, context=None):
    """A retained handoff only records Activity. It never enters live dispatch."""
    try:
        from .domain.history import NOTE_HISTORY_TARGET

        target = NOTE_HISTORY_TARGET if event.note else event.entry_id
        entry = activity_entry(hass, target, note=event.note)
        if entry is None or entry.entry_id != event.entry_id:
            return True  # Retire the row without attributing it to a replacement.
        return _record(
            hass,
            entry,
            target,
            event.kind,
            source=event.source,
            context=context,
            note=event.note,
            delivery=event,
        )
    except Exception:
        return False


def emit(
    hass,
    entry_id,
    kind,
    *,
    source=None,
    reason=None,
    context=None,
    script_entity_id=None,
    script_name=None,
    note=False,
):
    """Best effort, loop-side and bounded. Failures cannot affect the actual operation."""
    try:
        if hass is None or kind not in KINDS:
            return
        from .native_board_events import emit as emit_native

        entry = activity_entry(hass, entry_id, note=note)
        if entry is None:
            return
        # Device triggers are independent of the Activity recording preference.
        emit_native(hass, entry.entry_id, kind, context=context, target=entry_id)
        if note and kind in {"published", "rotation_member"}:
            update_note_publication_status(hass, entry)
        return _record(
            hass,
            entry,
            entry_id,
            kind,
            source=source,
            context=context,
            note=note,
            reason=reason,
            script_entity_id=script_entity_id,
            script_name=script_name,
        )
    except Exception:
        # No exception text, document, identity or content is logged here.
        return False


def _record(
    hass,
    entry,
    target,
    kind,
    *,
    source,
    context,
    note,
    delivery=None,
    reason=None,
    script_entity_id=None,
    script_name=None,
):
    # Recheck preferences after settlement and on every retry, before resolving
    # native metadata. Opting out retires an already queued event.
    if not recording_enabled(entry, kind, note=note):
        return delivery is not None
    device = device_for(hass, target, entry.entry_id)
    if device is None:
        return False
    data = dict(version=1, device_id=device.id, entry_id=target, kind=kind)
    if entity := entity_for(hass, entry.entry_id, note=note):
        data["entity_id"] = entity
    if source in PUBLICATION_SOURCES:
        data["source"] = source
    if delivery is not None:
        data.update(activity_id=delivery.identity, occurred_utc=delivery.occurred_utc)
    if reason in REASONS:
        data["reason"] = reason
    if kind.startswith("script_") and script_identity(script_entity_id):
        data["script_entity_id"] = script_entity_id
        if name := label(script_name):
            data["script_name"] = name
    hass.bus.async_fire(EVENT, data, context=context)
    return True


class BoardObservation:
    """Each target keeps a transient refresh baseline, seeded by its own commits."""

    def __init__(self, notify):
        self._notify = notify
        self._last_observation = None

    def acknowledged(self, message):
        self._last_observation = message

    def observed(self, message, *, suppress=False):
        if suppress:
            return
        previous, self._last_observation = self._last_observation, message
        if previous is not None and previous != message:
            self._notify("observed")


class BoardActivity(BoardObservation):
    """The coordinator owns provider health independently of frame changes."""

    def __init__(self, hass, entry_id):
        super().__init__(lambda kind: emit(hass, entry_id, kind))
        self.health = None
        self.failures = 0

    def connection(self, success):
        if success:
            self.failures = 0
            if self.health is False:
                self._notify("connection_restored")
            self.health = True
        else:
            self.failures += 1
            if self.failures >= 2 and self.health is True:
                self.health = False
                self._notify("connection_lost")


def publication_activity_kind(outcome, source):
    return {
        "published": "rotation_member" if source == "rotation" else "published",
        "publish_failed": "failed",
        "publish_blocked": "blocked",
        "uncertain": "uncertain",
    }.get(outcome)


def publication_source():
    from .publication_scope import PUBLICATION_SCOPE
    from .publish_action_dispatch import ACTION_ORIGIN, ROTATION_ACTION_METADATA

    if ROTATION_ACTION_METADATA.get() is not None:
        return "rotation"
    if ACTION_ORIGIN.get():
        return "script"
    scope = PUBLICATION_SCOPE.get()
    return "schedule" if scope is not None and scope.scheduled else SOURCE.get()


def emit_target(target, kind, **kwargs):
    owner = getattr(target, "publication_events", None)
    if owner is not None:
        owner.notify(kind, **kwargs)


def schedule_misses(notify):
    """Return a worker callback bound to this occurrence's loop and device."""
    loop = asyncio.get_running_loop()

    def report(reasons):
        for reason in reasons:
            notify("schedule_skipped", source="schedule", reason=reason)

    def committed(reasons):
        if reasons:
            try:
                loop.call_soon_threadsafe(report, reasons)
            except RuntimeError:
                # A retired HA loop cannot accept events. Never replay on reload.
                pass

    return committed
