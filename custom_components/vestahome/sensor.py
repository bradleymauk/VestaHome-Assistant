"""A content-free native Activity source for physical and virtual boards."""

from .platform_setup import measure

with measure("sensor_import"):
    from homeassistant.components.sensor import SensorEntity
    from homeassistant.helpers.device_registry import DeviceInfo
    from homeassistant.helpers.entity import EntityCategory

    from .const import CONF_PLAYGROUND, DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    from .native_status import sensors

    with measure("sensor_callback"):
        async_add_entities([BoardActivitySource(entry), *sensors(hass, entry)])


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
    _attr_icon = "mdi:timeline-text-outline"

    def __init__(self, entry):
        self._attr_unique_id = f"{entry.entry_id}_activity"
        virtual = entry.data.get(CONF_PLAYGROUND) is True
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="VestaHome" if virtual else "Vestaboard",
            model="Playground" if virtual else "Flagship",
        )
