"""Last verified connection health without exposing board content to Recorder."""

from typing import TYPE_CHECKING

from .platform_setup import measure

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .native_entry import VestaHomeConfigEntry

PARALLEL_UPDATES = 0

with measure("binary_sensor_import"):
    from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

    from .board_settings_host import board_visible, listen_board_visibility
    from .entity import BoardEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VestaHomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    with measure("binary_sensor_callback"):
        async_add_entities([BoardConnection(entry)])


class BoardConnection(BoardEntity, BinarySensorEntity):
    """Connected means the latest read succeeded, not continuous reachability."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _unrecorded_attributes = frozenset({"vestahome_visible"})

    def __init__(self, entry):
        super().__init__(entry, "connection")
        self._entry_id = entry.entry_id

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(
            listen_board_visibility(self.hass, self._entry_id, self.async_write_ha_state)
        )

    @property
    def extra_state_attributes(self):
        return {"vestahome_visible": board_visible(self.hass, self._entry_id)}

    @property
    def is_on(self):
        return self.coordinator.last_update_success
