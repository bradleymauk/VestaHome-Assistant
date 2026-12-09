"""A content-free native Activity source for physical and virtual boards."""

from typing import TYPE_CHECKING

from .platform_setup import measure

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .native_entry import VestaHomeConfigEntry

PARALLEL_UPDATES = 0

with measure("sensor_import"):
    from homeassistant.components.sensor import SensorEntity
    from homeassistant.helpers.device_registry import DeviceInfo
    from homeassistant.helpers.entity import EntityCategory

    from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VestaHomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    from .activity import note_activity_entry
    from .native_status import sensors

    with measure("sensor_callback"):
        sources = [BoardActivitySource(entry), *sensors(hass, entry)]
        if entry is note_activity_entry(hass):
            sources.append(BoardActivitySource(entry, note=True))
        async_add_entities(sources)


class BoardActivitySource(SensorEntity):
    """Stable native filter identity, not a second event feed or content sensor.

    HA's full Activity page expands device/integration targets to entities before
    querying Recorder. A nonnumeric ready state makes that source selectable;
    events carry its actual registry ID without generating per-event state writes.
    """

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "activity"
    _attr_should_poll = False
    _attr_native_value = "ready"

    def __init__(self, entry, *, note=False):
        if note:
            from .note_playground import TARGET_ID

            self._attr_unique_id = f"{entry.entry_id}_note_activity"
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, TARGET_ID)},
                name="Playground Assistant Note",
                manufacturer="VestaHome",
                model="Playground Note",
            )
            return
        self._attr_unique_id = f"{entry.entry_id}_activity"
        from .native_status import device_info

        self._attr_device_info = device_info(entry)
