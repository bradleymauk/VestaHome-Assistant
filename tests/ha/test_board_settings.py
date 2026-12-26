"""Auth/registration and actual HA executor persistence; isolated Linux lane only."""

import json

from custom_components.vestahome import async_setup
from custom_components.vestahome.board_settings_host import DATA_KEY
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from tests.ha.test_board_management import draft
from tests.ha.test_websocket import dispatch
from tests.ha.test_websocket import loaded as loaded
from tests.ha.ws_helpers import connection


async def request(hass, action="read", settings=None, *, admin=True):
    await hass.async_block_till_done()
    observer = hass.data[LIBRARY_KEY].native_room_observer
    if observer is not None and observer.task is not None:
        await observer.task
    client, responses = connection(hass, admin=admin)
    command = {"id": 1, "type": "vestahome/board_management", "action": action}
    if settings is not None:
        command["settings"] = json.dumps(settings)
    reply = await dispatch(hass, client, responses, command)
    if action == "read" and admin:
        assert reply["success"], reply
    return reply


async def test_board_settings_require_admin_before_any_metadata_or_write(hass, loaded):
    assert await async_setup(hass, {})
    store = hass.data[DATA_KEY].store
    before = await hass.async_add_executor_job(store._run, store.backup_snapshot)
    result = await request(hass, admin=False)
    assert result["error"]["code"] == "unauthorized"
    assert await hass.async_add_executor_job(store._run, store.backup_snapshot) == before


async def test_save_is_atomic_reopens_and_leaves_current_and_keys_unchanged(hass, loaded):
    assert await async_setup(hass, {})
    before = (await request(hass))["result"]
    data = dict(loaded.data)
    current = loaded.runtime_data.data
    saved = await request(
        hass,
        "save",
        draft(before),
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
    reviewed = draft((await request(hass))["result"])
    assert (await request(hass, "save", reviewed))["success"]
    refused = await request(hass, "save", reviewed | {"preferred_entry_id": None})
    assert refused["error"]["code"] == "board_settings_changed"
    unknown = await request(hass, "save", reviewed | {"api_key": "synthetic-private"})
    assert "synthetic-private" not in str(unknown)
    assert (await request(hass))["result"]["preferred_entry_id"] == loaded.entry_id


async def test_startup_selection_replaces_old_command_and_retains_appearance(hass, loaded):
    assert await async_setup(hass, {})
    client, responses = connection(hass, admin=True)
    old = {"id": 1, "type": "vestahome/board_settings", "action": "read"}
    assert (await dispatch(hass, client, responses, old))["error"]["code"] == "unknown_command"
    before = (await request(hass))["result"]
    selection = dict(
        preferred_entry_id=loaded.entry_id, revision=before["revision"], baseline=before["baseline"]
    )
    receipt = (await request(hass, "set_startup", selection))["result"]
    assert receipt == (await request(hass, "read_workspace"))["result"]
    after = receipt["boards"]
    assert after["preferred_entry_id"] == loaded.entry_id
    assert after["boards"] == before["boards"]
    stored = await hass.async_add_executor_job(hass.data[DATA_KEY].store.load)
    assert stored.profiles == ()
