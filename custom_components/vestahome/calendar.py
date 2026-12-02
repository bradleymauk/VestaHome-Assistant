"""Read-only native per-board schedule calendar; VestaHome remains the editor."""

from datetime import timedelta

from .platform_setup import measure

with measure("calendar_import"):
    from homeassistant.components.calendar import CalendarEntity, CalendarEvent
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.update_coordinator import CoordinatorEntity

    from .native_read import calendar_events
    from .native_status import device_info, owner


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([BoardScheduleCalendar(hass, entry)])


class BoardScheduleCalendar(CoordinatorEntity, CalendarEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "schedule"
    _attr_supported_features = 0
    _attr_should_poll = False
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, hass, entry):
        super().__init__(owner(hass, entry), context="calendar")
        self.entry = entry
        self.board = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_schedule"
        self._attr_device_info = device_info(entry)

    @property
    def available(self):
        return (
            getattr(self.entry, "runtime_data", None) is self.board
            and not self.board.closed
            and self.coordinator.last_update_success
        )

    @property
    def event(self):
        due = (self.coordinator.data or {}).get("next_publication")
        return (
            CalendarEvent(
                start=due, end=due + timedelta(minutes=1), summary="Scheduled board publication"
            )
            if due
            else None
        )

    async def async_get_events(self, hass, start_date, end_date):
        try:
            if not self.available:
                raise ValueError()
            events = await calendar_events(hass, self.entry.entry_id, start_date, end_date)
            if not self.available:
                raise ValueError()
            return [
                CalendarEvent(
                    start=row["start"],
                    end=row["end"],
                    summary=(
                        "Private scheduled publication"
                        if row["private"]
                        else "Scheduled board publication"
                    ),
                    description=self._description(row),
                    uid=row["uid"],
                )
                for row in events
            ]
        except Exception:
            raise HomeAssistantError("VestaHome schedule calendar is unavailable.") from None

    def _description(self, row):
        details = []
        if title := getattr(self.entry, "title", None):
            details.append(f"Target board: {title}")
        if row["author"]:
            details.append(f"Scheduled by: {row['author']}")
        if row["repeat"] in ("daily", "weekly"):
            details.append(f"Repeats: {row['repeat'].capitalize()}")
        if not row["private"] and row["publication_type"]:
            details.append(f"Publication type: {row['publication_type'].capitalize()}")
        return "\n".join(details)
