"""Native source registration/target resolution; isolated Linux HA harness only."""

from homeassistant.core import callback
from homeassistant.helpers import entity_registry
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids

from custom_components.vestahome.activity import EVENT, emit, entity_for
from tests_ha.test_entities import loaded as loaded
from tests_ha.test_playground import playground as playground


async def test_device_sources_resolve_physical_and_playground_activity_entities(
    hass, loaded, playground
):
    registry = entity_registry.async_get(hass)
    events = []

    @callback
    def observe(event):
        events.append(event)

    remove = hass.bus.async_listen(EVENT, observe)
    try:
        for entry in (loaded[0], playground):
            identity = entity_for(hass, entry.entry_id)
            assert identity is not None
            assert hass.states.get(identity).state == "ready"
            row = registry.async_get(identity)
            targets = async_extract_referenced_entity_ids(
                hass, TargetSelection({"device_id": [row.device_id]}), primary_entities_only=False
            )
            assert identity in targets.referenced | targets.indirectly_referenced
            renamed = identity + "_renamed"
            registry.async_update_entity(identity, new_entity_id=renamed)
            await hass.async_block_till_done()
            emit(hass, entry.entry_id, "published")
            await hass.async_block_till_done()
            assert events[-1].data["entity_id"] == renamed
            assert events[-1].data["device_id"] == row.device_id
    finally:
        remove()
