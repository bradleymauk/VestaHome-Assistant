"""User-initiated, read-only refresh through the shared coordinator."""

from typing import TYPE_CHECKING

from .platform_setup import measure

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .native_entry import VestaHomeConfigEntry

PARALLEL_UPDATES = 0

with measure("button_import"):
    from homeassistant.components.button import ButtonEntity
    from homeassistant.exceptions import HomeAssistantError

    from .const import DOMAIN
    from .entity import BoardEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VestaHomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    with measure("button_callback"):
        async_add_entities([BoardRefresh(entry)])


class BoardRefresh(BoardEntity, ButtonEntity):
    """Request a batched read; never publish or enable the Local API."""

    def __init__(self, entry):
        super().__init__(entry, "refresh")

    async def async_press(self):
        if self.coordinator.closed:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="refresh_failed")
        await self.coordinator.async_request_refresh()
        if self.coordinator.closed or not self.coordinator.last_update_success:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="refresh_failed")
