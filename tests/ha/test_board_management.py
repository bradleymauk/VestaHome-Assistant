"""Native registries and registered admin command; isolated installed HA lane."""

import json
from unittest.mock import AsyncMock, patch

from homeassistant.helpers import area_registry, device_registry

from custom_components.vestahome import async_setup
from custom_components.vestahome.board_settings_host import DATA_KEY
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from tests.ha.test_websocket import dispatch
from tests.ha.test_websocket import loaded as loaded
from tests.ha.ws_helpers import connection


async def request(hass, action="read", settings=None, *, admin=True):
    await hass.async_block_till_done()
    observer = hass.data[LIBRARY_KEY].native_room_observer
    if observer is not None and observer.task is not None:
        # HA's general idle helper does not own this retained metadata worker.
        # Finish the synthetic Area event before submitting the next user action.
        await observer.task
    client, responses = connection(hass, admin=admin)
    command = {"id": 1, "type": "vestahome/board_management", "action": action}
    if settings is not None:
        command["settings"] = json.dumps(settings)
    reply = await dispatch(hass, client, responses, command)
    if action == "read" and admin:
        assert reply["success"], reply
    return reply


def draft(before):
    native = [
        {
            key: board[key]
            for key in (
                "entry_id",
                "name",
                "virtual",
                "device_id",
                "area_id",
                "polling",
                "special_bit",
                "board_id",
                "origin",
                "subscribe_to_updates",
                "poll_interval_minutes",
            )
            if key in board
        }
        for board in before["boards"]
    ]
    return {
        "revision": before["revision"],
        "baseline": before["baseline"],
        "preferred_entry_id": native[0]["entry_id"],
        "appearances": [{"entry_id": native[0]["entry_id"], "appearance": "White"}],
        "native_before": native,
        "native_after": [dict(row) for row in native],
    }


async def test_combined_command_requires_admin_without_mutating_settings(hass, loaded):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    before = await hass.async_add_executor_job(owner.store.load)
    reply = await request(hass, admin=False)
    assert reply["error"]["code"] == "unauthorized"
    assert await hass.async_add_executor_job(owner.store.load) == before
    assert await hass.async_add_executor_job(owner.store.load_intent) is None


async def test_combined_native_name_area_polling_and_preferences_without_publishing(hass, loaded):
    assert await async_setup(hass, {})
    devices = device_registry.async_get(hass)
    device = devices.async_get_device_by_identifier(("vestahome", loaded.entry_id), loaded.entry_id)
    assert device is not None
    area = area_registry.async_get(hass).async_create("Synthetic Office")
    before = (await request(hass))["result"]
    original_data, current = dict(loaded.data), loaded.runtime_data.data
    edit = draft(before)
    edit["native_after"][0].update(name="Synthetic renamed", area_id=area.id, polling=True)
    with (
        patch.object(hass.config_entries, "async_reload", AsyncMock(return_value=True)) as reload,
        patch("custom_components.vestahome.coordinator.async_publish_message") as publish,
    ):
        saved = await request(hass, "save", edit)
        assert saved["success"], saved
        reload.assert_awaited_once_with(loaded.entry_id)
        publish.assert_not_called()
    assert loaded.title == "Synthetic renamed" and not loaded.pref_disable_polling
    assert devices.async_get(device.id).area_id == area.id
    assert loaded.data == original_data and loaded.runtime_data.data == current
    assert saved["result"]["preferred_entry_id"] == loaded.entry_id
    assert saved["result"]["boards"][0]["appearance"] == "White"
    assert saved["result"]["recovery"] is None


async def test_native_external_edit_fences_old_combined_draft_and_preserves_credential(
    hass, loaded
):
    assert await async_setup(hass, {})
    before = (await request(hass))["result"]
    original_data = dict(loaded.data)
    hass.config_entries.async_update_entry(loaded, title="External name")
    reply = await request(hass, "save", draft(before))
    assert reply["error"]["code"] == "board_settings_changed"
    assert loaded.title == "External name" and loaded.data == original_data
    assert await hass.async_add_executor_job(hass.data[DATA_KEY].store.load_intent) is None
