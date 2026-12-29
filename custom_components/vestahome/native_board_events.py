"""Bounded automation notifications independent of Activity recording preferences."""

EVENT = "vestahome_board_event"
KEY = "vestahome_native_automations"
CONNECTION_KINDS = ("connection_lost", "connection_restored")


def device_scope(hass, device):
    """Resolve exactly one registry member and its logical board, never its label."""
    from .const import CONF_PLAYGROUND, DOMAIN, PLAYGROUND_UNIQUE_ID
    from .domain.history import NOTE_HISTORY_TARGET

    if device is None:
        return None
    identities = [value for domain, value in device.identifiers if domain == DOMAIN]
    if len(identities) != 1:
        return None
    target = identities[0]
    owners = set(getattr(device, "config_entries", ()))
    if owner := getattr(device, "config_entry_id", None):
        owners.add(owner)
    matches = []
    for key in owners:
        entry = hass.config_entries.async_get_entry(key)
        if entry is None or entry.domain != DOMAIN:
            continue
        if target == key or (
            target == NOTE_HISTORY_TARGET
            and entry.data.get(CONF_PLAYGROUND) is True
            and entry.unique_id == PLAYGROUND_UNIQUE_ID
        ):
            matches.append((key, target))
    return matches[0] if len(matches) == 1 else None


def event_scope(entry_id, target):
    """The entry board already has a unique key. Bind its sibling to both IDs."""
    if entry_id == target:
        return {"entry_id": entry_id}
    return {"entry_id": target, "config_entry_id": entry_id}


def supports_trigger(hass, identity, kind):
    """Only provider reads can report a change in connection health."""
    from .const import CONF_PLAYGROUND

    if kind not in CONNECTION_KINDS:
        return True
    owner, target = identity
    entry = hass.config_entries.async_get_entry(owner)
    return owner == target and entry is not None and entry.data.get(CONF_PLAYGROUND) is not True


KINDS = (
    "observed",
    "schedule_skipped",
    "rotation_started",
    "rotation_completed",
    "rotation_interrupted",
    *CONNECTION_KINDS,
)


def emit(hass, entry_id, kind, *, context=None, target=None):
    if kind in KINDS:
        _fire(hass, entry_id, kind, context, target)


def emit_note_outcome(hass, entry_id, outcome, context):
    """Use the logical device channel once per live attempt, independently of Activity."""
    from .domain.history import NOTE_HISTORY_TARGET

    if outcome in {"published", "publish_blocked", "publish_failed"}:
        _fire(hass, entry_id, outcome, context, NOTE_HISTORY_TARGET)


def _fire(hass, entry_id, kind, context, target):
    if hass is None or not getattr(hass, "data", {}).get(KEY):
        return
    try:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is not None and entry.domain == "vestahome":
            hass.bus.async_fire(
                EVENT,
                {"version": 1, **event_scope(entry_id, target or entry_id), "kind": kind},
                context=context,
            )
    except Exception:
        # Notifications never reinterpret delivery, receipts or recovery.
        return
