"""Real HA registry/service/callback acceptance over fake action handlers only."""

import asyncio

from homeassistant.helpers import entity_registry
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.publish_action_settings import baseline
from custom_components.vestahome.publish_actions_host import setup_publish_actions


async def test_registry_identity_rename_uses_stable_script_service_and_native_options(hass):
    entry = MockConfigEntry(domain="vestahome", data={"board_id": "synthetic-id"})
    entry.add_to_hass(hass)
    registry = entity_registry.async_get(hass)
    script = registry.async_get_or_create(
        "script", "script", "synthetic_action", suggested_object_id="synthetic_action"
    )
    hass.states.async_set(script.entity_id, "off")
    calls = []

    async def action(call):
        calls.append(call)

    hass.services.async_register("script", "synthetic_action", action)
    host = setup_publish_actions(hass)
    assert setup_publish_actions(hass) is host
    try:
        selected = dict(version=1, registry_id=script.id, entity_id=script.entity_id)
        host.save(entry.entry_id, baseline(None), selected, lambda: None)
        renamed = registry.async_update_entity(
            script.entity_id, new_entity_id="script.renamed_action"
        )
        hass.states.async_set(renamed.entity_id, "off")
        host.acknowledged(host.capture(entry.entry_id))
        await asyncio.gather(*tuple(host.dispatcher.tasks))
        assert len(calls) == 1
        assert calls[0].data["vestahome"]["board_id"] == "synthetic-id"
        assert calls[0].data["vestahome"]["publisher_id"] == "vestahome_assistant"
        assert host.snapshot()["boards"][0]["outcome"] == "completed"
    finally:
        await host.stop()


async def test_automation_invocation_keeps_conditions_and_identity_namespace(hass):
    entry = MockConfigEntry(domain="vestahome", data={"board_id": "synthetic-id"})
    entry.add_to_hass(hass)
    registry = entity_registry.async_get(hass)
    automation = registry.async_get_or_create("automation", "automation", "synthetic_automation")
    hass.states.async_set(automation.entity_id, "on")
    calls = []

    async def action(call):
        calls.append(call)

    hass.services.async_register("automation", "trigger", action)
    host = setup_publish_actions(hass)
    try:
        host.save(
            entry.entry_id,
            baseline(None),
            dict(version=1, registry_id=automation.id, entity_id=automation.entity_id),
            lambda: None,
        )
        host.acknowledged(host.capture(entry.entry_id))
        await asyncio.gather(*tuple(host.dispatcher.tasks))
        assert calls[0].data["skip_condition"] is False
        assert set(calls[0].data["variables"]) == {"vestahome"}
    finally:
        await host.stop()
