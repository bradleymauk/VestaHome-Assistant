"""Auth/registration and actual HA executor persistence; isolated Linux lane only."""

import json

from custom_components.vestahome import async_setup
from custom_components.vestahome.board_settings_host import DATA_KEY
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.board_settings_websocket import COMMAND
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from tests_ha.test_websocket import dispatch
from tests_ha.test_websocket import loaded as loaded
from tests_ha.ws_helpers import connection


async def request(hass, action="read", settings=None, *, admin=True):
    await hass.async_block_till_done()
    observer = hass.data[LIBRARY_KEY].native_room_observer
    if observer is not None and observer.task is not None:
        await observer.task
    client, responses = connection(hass, admin=admin)
    command = {"id": 1, "type": COMMAND, "action": action}
    if settings is not None:
        command["settings"] = json.dumps(settings)
    reply = await dispatch(hass, client, responses, command)
    if action == "read" and admin:
        assert reply["success"], reply
    return reply


async def test_board_settings_require_admin_before_any_metadata_or_write(hass, loaded):
    assert await async_setup(hass, {})
    result = await request(hass, admin=False)
    assert result["error"]["code"] == "unauthorized"
    assert not hass.data[DATA_KEY].store.directory.exists()


async def test_save_is_atomic_reopens_and_leaves_current_and_keys_unchanged(hass, loaded):
    assert await async_setup(hass, {})
    before = (await request(hass))["result"]
    data = dict(loaded.data)
    current = loaded.runtime_data.data
    saved = await request(
        hass,
        "save",
        {
            "revision": before["revision"],
            "preferred_entry_id": loaded.entry_id,
            "appearances": [{"entry_id": loaded.entry_id, "appearance": "White"}],
        },
    )
    assert saved["success"]
    reread = (await request(hass))["result"]
    assert reread["boards"][0]["appearance"] == "White"
    assert reread["preferred_entry_id"] == loaded.entry_id
    state = await hass.async_add_executor_job(
        BoardSettingsStore(hass.data[DATA_KEY].store.directory).load
    )
    assert state.preferred == loaded.entry_id
    assert loaded.data == data and loaded.runtime_data.data == current


async def test_stale_or_unknown_fields_are_rejected_without_overwriting(hass, loaded):
    assert await async_setup(hass, {})
    draft = {
        "revision": "0",
        "preferred_entry_id": loaded.entry_id,
        "appearances": [{"entry_id": loaded.entry_id, "appearance": "White"}],
    }
    assert (await request(hass, "save", draft))["success"]
    refused = await request(hass, "save", draft | {"preferred_entry_id": None})
    assert refused["error"]["code"] == "stale_board_settings"
    unknown = await request(hass, "save", draft | {"api_key": "synthetic-private"})
    assert "synthetic-private" not in str(unknown)
    assert (await request(hass))["result"]["preferred_entry_id"] == loaded.entry_id
