"""Real HA registry/service/callback acceptance over fake action handlers only."""

import asyncio

import pytest
from homeassistant.helpers import entity_registry
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.publish_action_dispatch import ACTION_ORIGIN
from custom_components.vestahome.publish_action_settings import PublishActionError, baseline
from custom_components.vestahome.publish_actions_host import setup_publish_actions


async def test_registry_identity_rename_uses_script_start_and_native_options(hass):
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

    hass.services.async_register("script", "turn_on", action)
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
        assert calls[0].data["entity_id"] == "script.renamed_action"
        assert calls[0].data["variables"]["vestahome"]["board_id"] == "synthetic-id"
        assert calls[0].data["variables"]["vestahome"]["publisher_id"] == "vestahome_assistant"
        assert host.snapshot()["boards"][0]["outcome"] == "completed"
    finally:
        await host.stop()


async def test_automation_assignment_is_rejected_without_service_calls(hass):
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
        with pytest.raises(PublishActionError, match="invalid_publish_action"):
            host.save(
                entry.entry_id,
                baseline(None),
                dict(version=1, registry_id=automation.id, entity_id=automation.entity_id),
                lambda: None,
            )
        host.acknowledged(host.capture(entry.entry_id))
        await asyncio.gather(*tuple(host.dispatcher.tasks))
        assert not calls
    finally:
        await host.stop()


async def test_native_script_sequence_outlives_start_and_retains_origin(hass):
    entry = MockConfigEntry(domain="vestahome", data={"board_id": "synthetic-id"})
    entry.add_to_hass(hass)
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def hold(call):
        assert ACTION_ORIGIN.get()
        calls.append(call)
        entered.set()
        await release.wait()

    hass.services.async_register("synthetic", "hold", hold)
    assert await async_setup_component(
        hass,
        "script",
        {
            "script": {
                "synthetic_action": {
                    "sequence": [
                        {
                            "action": "synthetic.hold",
                            "data": {"publisher": "{{ vestahome.publisher_id }}"},
                        }
                    ]
                }
            }
        },
    )
    await hass.async_block_till_done()
    registry = entity_registry.async_get(hass)
    entity_id = registry.async_get_entity_id("script", "script", "synthetic_action")
    script = registry.async_get(entity_id)
    host = setup_publish_actions(hass)
    try:
        host.save(
            entry.entry_id,
            baseline(None),
            dict(version=1, registry_id=script.id, entity_id=entity_id),
            lambda: None,
        )
        host.acknowledged(host.capture(entry.entry_id))
        await asyncio.wait_for(asyncio.gather(*tuple(host.dispatcher.tasks)), 2)
        await asyncio.wait_for(entered.wait(), 2)
        assert not release.is_set()
        assert hass.states.get(entity_id).state == "on"
        assert calls[0].data["publisher"] == "vestahome_assistant"
        assert host.snapshot()["boards"][0]["outcome"] == "completed"
    finally:
        release.set()
        await hass.async_block_till_done()
        await host.stop()
