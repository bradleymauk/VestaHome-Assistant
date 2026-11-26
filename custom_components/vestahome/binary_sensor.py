"""Last verified connection health without exposing board content to Recorder."""

from .platform_setup import measure

with measure("binary_sensor_import"):
    from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

    from .entity import BoardEntity


async def async_setup_entry(hass, entry, async_add_entities):
    with measure("binary_sensor_callback"):
        async_add_entities([BoardConnection(entry)])


class BoardConnection(BoardEntity, BinarySensorEntity):
    """Connected means the latest read succeeded, not continuous reachability."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, entry):
        super().__init__(entry, "connection")

    @property
    def is_on(self):
        return self.coordinator.last_update_success
