"""Native source registration/target resolution; isolated Linux HA harness only."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import callback
from homeassistant.helpers import entity_registry
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids

from custom_components.vestahome import async_unload_entry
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


@pytest.mark.parametrize("physical", [False, True])
async def test_disabled_renamed_source_keeps_device_recording_without_invented_entity(
    hass, loaded, playground, physical
):
    entry = loaded[0] if physical else playground
    registry = entity_registry.async_get(hass)
    identity = entity_for(hass, entry.entry_id)
    assert identity is not None
    row = registry.async_get(identity)
    renamed = identity + "_disabled_case"
    events = []

    @callback
    def observe(event):
        events.append(event)

    remove = hass.bus.async_listen(EVENT, observe)
    try:
        registry.async_update_entity(identity, new_entity_id=renamed)
        await hass.async_block_till_done()
        assert entity_for(hass, entry.entry_id) == renamed
        registry.async_update_entity(
            renamed, disabled_by=entity_registry.RegistryEntryDisabler.USER
        )
        await hass.async_block_till_done()
        assert entity_for(hass, entry.entry_id) is None
        emit(hass, entry.entry_id, "published")
        await hass.async_block_till_done()
        assert len(events) == 1
        assert events[0].data["device_id"] == row.device_id
        assert not events[0].data.get("entity_id")
    finally:
        remove()
        registry.async_update_entity(renamed, disabled_by=None)
        await hass.async_block_till_done()


@pytest.mark.parametrize("physical", [False, True])
async def test_platform_unload_refusal_keeps_activity_owner_and_native_state(
    hass, loaded, playground, physical
):
    entry = loaded[0] if physical else playground
    owner = entry.runtime_data
    identity = entity_for(hass, entry.entry_id)
    assert identity is not None
    before = hass.states.get(identity)
    assert before is not None
    with (
        patch.object(
            hass.config_entries, "async_unload_platforms", new=AsyncMock(return_value=False)
        ) as unload,
        patch.object(owner, "async_shutdown", new=AsyncMock()) as shutdown,
    ):
        assert not await async_unload_entry(hass, entry)
        unload.assert_awaited_once()
        shutdown.assert_not_awaited()
        assert entry.runtime_data is owner
        assert not owner.closed
        assert entity_for(hass, entry.entry_id) == identity
        assert hass.states.get(identity) is before
