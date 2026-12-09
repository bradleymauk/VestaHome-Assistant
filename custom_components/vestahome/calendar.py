"""Read-only native per-board schedule calendar; VestaHome remains the editor."""

from datetime import timedelta
from typing import TYPE_CHECKING

from .platform_setup import measure

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .native_entry import VestaHomeConfigEntry

PARALLEL_UPDATES = 0

with measure("calendar_import"):
    from homeassistant.components.calendar import CalendarEntity, CalendarEvent
    from homeassistant.core import callback
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers.dispatcher import async_dispatcher_connect
    from homeassistant.helpers.update_coordinator import CoordinatorEntity

    from .activity import note_activity_entry
    from .board_settings_host import board_visibility_stamp, board_visible, listen_board_visibility
    from .const import DOMAIN
    from .domain.history import NOTE_HISTORY_TARGET
    from .native_read import calendar_events
    from .native_status import device_info, note_device_info, owner
    from .note_playground import STORAGE_KEY, VISIBILITY_SIGNAL


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VestaHomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    calendars = [BoardScheduleCalendar(hass, entry)]
    if entry is note_activity_entry(hass):
        calendars.append(BoardScheduleCalendar(hass, entry, note=True))
    async_add_entities(calendars)


class BoardScheduleCalendar(CoordinatorEntity, CalendarEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "schedule"
    _attr_supported_features = 0
    _attr_should_poll = False

    def __init__(self, hass, entry, *, note=False):
        super().__init__(owner(hass, entry, note=note), context="calendar")
        self.entry = entry
        self._hass = hass
        self.board = entry.runtime_data
        self._note = note
        self._target_id = NOTE_HISTORY_TARGET if note else entry.entry_id
        self._attr_unique_id = f"{entry.entry_id}_{'note_schedule' if note else 'schedule'}"
        self._attr_device_info = note_device_info() if note else device_info(entry)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if self._note:
            self.async_on_remove(
                async_dispatcher_connect(self._hass, VISIBILITY_SIGNAL, self._refresh_note)
            )
        else:
            self.async_on_remove(
                listen_board_visibility(self._hass, self.entry.entry_id, self._sync_visibility)
            )
        self._sync_visibility(write_state=False)

    @callback
    def _refresh_note(self):
        self.async_write_ha_state()
        self._hass.async_create_task(self.coordinator.async_request_refresh())

    @callback
    def _handle_coordinator_update(self):
        if self._note:
            self._sync_visibility(write_state=False)
        super()._handle_coordinator_update()

    @callback
    def _sync_visibility(self, *, write_state=True):
        if getattr(self.entry, "runtime_data", None) is not self.board or self.board.closed:
            return
        if write_state:
            self.async_write_ha_state()
        if (
            self._note
            and (self.coordinator.data or {}).get("visibility_stamp") != self._visibility_stamp()
        ):
            return
        registry = er.async_get(self._hass)
        entry = registry.async_get(self.entity_id)
        if entry is None:
            return
        visible = self._visible()
        if not visible and entry.hidden_by is None:
            registry.async_update_entity(
                self.entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION
            )
        elif visible and entry.hidden_by is er.RegistryEntryHider.INTEGRATION:
            registry.async_update_entity(self.entity_id, hidden_by=None)

    def _visible(self):
        if self._note:
            data = self.coordinator.data or {}
            return (
                data.get("visible", False)
                and data.get("visibility_stamp") == self._visibility_stamp()
            )
        return board_visible(self._hass, self.entry.entry_id)

    @property
    def available(self):
        return (
            getattr(self.entry, "runtime_data", None) is self.board
            and not self.board.closed
            and self._visible()
            and self.coordinator.last_update_success
        )

    @property
    def event(self):
        data = self.coordinator.data or {}
        if not self.available or data.get("visibility_stamp") != self._visibility_stamp():
            return None
        due = data.get("next_publication")
        return (
            CalendarEvent(
                start=due, end=due + timedelta(minutes=1), summary="Scheduled board publication"
            )
            if due
            else None
        )

    def _visibility_stamp(self):
        if self._note:
            note = self._hass.data.get(STORAGE_KEY)
            return (note, note.visibility_epoch) if note is not None else None
        return board_visibility_stamp(self._hass, self.entry.entry_id)

    async def async_get_events(self, hass, start_date, end_date):
        try:
            if not self._visible():
                return []
            if not self.available:
                raise ValueError()
            stamp = self._visibility_stamp()
            events = await calendar_events(hass, self._target_id, start_date, end_date)
            if not self._visible() or self._visibility_stamp() != stamp:
                return []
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
            if self._note and not self._visible():
                return []
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="schedule_calendar_unavailable",
            ) from None

    def _description(self, row):
        details = []
        if title := (
            "Playground Assistant Note" if self._note else getattr(self.entry, "title", None)
        ):
            details.append(f"Target board: {title}")
        if row["author"]:
            details.append(f"Scheduled by: {row['author']}")
        if row["repeat"] in ("daily", "weekly"):
            details.append(f"Repeats: {row['repeat'].capitalize()}")
        if not row["private"] and row["publication_type"]:
            details.append(f"Publication type: {row['publication_type'].capitalize()}")
        return "\n".join(details)
