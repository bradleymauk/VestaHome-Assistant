"""Native HA room inheritance; supported Linux harness only, never owner data."""

from dataclasses import replace

from homeassistant.helpers import area_registry, device_registry, entity_registry
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids

from custom_components.vestahome.board_native import NativeBoards
from custom_components.vestahome.const import DOMAIN
from tests.ha.test_entities import entity_ids
from tests.ha.test_entities import loaded as loaded
from tests.ha.test_playground import playground as playground


def selected_in_room(hass, room):
    selection = async_extract_referenced_entity_ids(
        hass, TargetSelection({"area_id": [room]}), primary_entities_only=False
    )
    return selection.referenced | selection.indirectly_referenced


async def check_lifecycle(hass, entry, existing_entities):
    native = NativeBoards(hass)
    registry = entity_registry.async_get(hass)
    areas = area_registry.async_get(hass)
    first = areas.async_create("Synthetic room one")
    second = areas.async_create("Synthetic room two")
    override = areas.async_create("Synthetic entity override")

    def current():
        return next(row for row in native.capture() if row.entry_id == entry.entry_id)

    original = current()
    assert original.device_id is not None
    native.apply(original, replace(original, area_id=first.id))
    await hass.async_block_till_done()
    # A future entity supplies the same device identifier, not a copied area.
    future = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}_future_room_case",
        config_entry=entry,
        device_id=original.device_id,
    )
    inherited = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}_future_inherited_room_case",
        config_entry=entry,
        device_id=original.device_id,
    )
    associated = set(existing_entities) | {future.entity_id, inherited.entity_id}
    assert all(
        registry.async_get(identity).device_id == original.device_id for identity in associated
    )
    assert all(registry.async_get(identity).area_id is None for identity in associated)
    assert associated <= selected_in_room(hass, first.id)

    registry.async_update_entity(
        future.entity_id, name="Synthetic entity override", area_id=override.id
    )
    native.apply(current(), replace(current(), area_id=second.id))
    await hass.async_block_till_done()
    assert not associated & selected_in_room(hass, first.id)
    assert (set(existing_entities) | {inherited.entity_id}) <= selected_in_room(hass, second.id)
    assert future.entity_id not in selected_in_room(hass, second.id)
    assert future.entity_id in selected_in_room(hass, override.id)

    areas.async_update(second.id, name="Renamed synthetic room")
    assert current().area_id == second.id
    native.apply(current(), replace(current(), area_id=None))
    await hass.async_block_till_done()
    assert not associated & selected_in_room(hass, second.id)
    assert registry.async_get(future.entity_id).area_id == override.id
    assert future.entity_id in selected_in_room(hass, override.id)
    assert device_registry.async_get(hass).async_get(original.device_id).area_id is None


async def test_physical_entities_and_future_entities_follow_device_room_with_overrides(
    hass, loaded
):
    entry, _read = loaded
    await check_lifecycle(hass, entry, entity_ids(hass, entry))


async def test_virtual_future_entities_follow_the_same_device_room_rule(hass, playground):
    from custom_components.vestahome.activity import entity_for

    identity = entity_for(hass, playground.entry_id)
    assert identity is not None
    await check_lifecycle(hass, playground, (identity,))
