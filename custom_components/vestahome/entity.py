"""Config-entry-scoped entity identity and shared coordinator ownership."""

from .platform_setup import measure

with measure("entity_import"):
    from homeassistant.const import Platform
    from homeassistant.helpers.device_registry import DeviceInfo
    from homeassistant.helpers.entity import EntityCategory
    from homeassistant.helpers.update_coordinator import CoordinatorEntity

    from .const import DOMAIN
    from .coordinator import BoardCoordinator

PLATFORMS = (Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR, Platform.CALENDAR)


class BoardEntity(CoordinatorEntity[BoardCoordinator]):
    """Identity follows the configured connection, not an unverified serial ID."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, key):
        super().__init__(entry.runtime_data, context=key)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Vestaboard",
            model=getattr(self.coordinator, "product", "Flagship"),
        )

    @property
    def available(self):
        """Diagnostics/refresh remain usable after a failed read, until shutdown."""
        return not self.coordinator.closed

    async def async_added_to_hass(self):
        with measure("entity_added"):
            await super().async_added_to_hass()
