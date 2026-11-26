"""Bounded automation notifications independent of Activity recording preferences."""

EVENT = "vestahome_board_event"
KEY = "vestahome_native_automations"
KINDS = frozenset(
    {
        "observed",
        "schedule_skipped",
        "rotation_started",
        "rotation_completed",
        "rotation_interrupted",
        "connection_lost",
        "connection_restored",
    }
)


def emit(hass, entry_id, kind, *, context=None):
    if hass is None or kind not in KINDS or not getattr(hass, "data", {}).get(KEY):
        return
    try:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is not None and entry.domain == "vestahome":
            hass.bus.async_fire(
                EVENT, {"version": 1, "entry_id": entry_id, "kind": kind}, context=context
            )
    except Exception:
        # Notifications never reinterpret delivery, receipts or recovery.
        return
