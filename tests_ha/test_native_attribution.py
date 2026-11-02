"""BACK-078 native HA managers/registries and real temporary actor persistence.

Linux runtime execution is separate from Windows foundation/source validation.
No HTTP listener, real login, board, stored token or production path is admitted.
"""

import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_RECONFIGURE, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.http import current_request

from custom_components.vestahome import async_remove_entry
from custom_components.vestahome.board_settings_host import DATA_KEY as SETTINGS_KEY
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.native_attribution import OPTION, SCOPE
from custom_components.vestahome.user_profiles import ASSISTANT_NAME, ProfileError
from tests_ha.native_attribution_helpers import DATA, DOMAIN, requesting
from tests_ha.native_attribution_helpers import native as native
from tests_ha.test_board_management import draft


@pytest.mark.parametrize("virtual", [False, True])
async def test_create_reload_and_worker_reopen_retain_original_actor(native, virtual):
    entry = await native.create(native.creator, virtual=virtual)
    stamp = dict(entry.options[OPTION])
    assert stamp["actor"] == native.creator.id and stamp["action"] == "create_board"
    before = await native.rows()
    assert before == (
        (SCOPE, "create_board", entry.entry_id + ":" + stamp["operation"], native.creator.id),
    )
    assert native.creator.id not in json.dumps(dict(entry.data))
    serialized = json.loads(json.dumps(entry.as_dict()))
    assert serialized["options"][OPTION] == stamp
    with requesting(native.reviewer):
        assert await native.hass.config_entries.async_reload(entry.entry_id)
    assert await native.rows() == before
    await native.reopen_library()
    assert await native.rows() == before
    owner = native.owner
    assert await owner.service._call(owner.profiles.request, native.creator.id, "read") == {
        "name": ASSISTANT_NAME
    }
    with pytest.raises(ProfileError):
        await native.hass.async_add_executor_job(
            owner.profiles.request, native.creator.id, "save", "Renamed creator"
        )
    assert await owner.service._call(owner.connected_library.history_author, before[0][3]) == {
        "name": ASSISTANT_NAME,
        "accent": None,
    }
    assert await native.rows() == before


@pytest.mark.parametrize("principal", [None, "nonadmin"])
async def test_missing_or_nonadmin_request_never_uses_forged_flow_actor(native, principal):
    user = None if principal is None else native.nonadmin
    entry = await native.create(user, virtual=True)
    assert OPTION not in entry.options
    assert await native.rows() == ()
    assert current_request.get() is None


@pytest.mark.parametrize("source", [SOURCE_RECONFIGURE, SOURCE_REAUTH])
async def test_reconfigure_and_reauth_keep_entry_identity_and_original_creation_stamp(
    native, source
):
    entry = await native.create(native.creator)
    creation = dict(entry.options[OPTION])
    flow = await native.hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": source, "entry_id": entry.entry_id},
        data=dict(entry.data) if source == SOURCE_REAUTH else None,
    )
    values = {"api_key": "synthetic-replacement-key"}
    if source == SOURCE_RECONFIGURE:
        values["origin"] = "http://synthetic-second.invalid:7000"
    with requesting(native.reviewer):
        result = await native.hass.config_entries.flow.async_configure(flow["flow_id"], values)
        await native.hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == (
        "reconfigure_successful" if source == SOURCE_RECONFIGURE else "reauth_successful"
    )
    assert native.hass.config_entries.async_get_entry(entry.entry_id) is entry
    assert entry.state is ConfigEntryState.LOADED
    edit = entry.options[OPTION]
    assert edit["actor"] == native.reviewer.id and edit["action"] == "edit_board"
    assert edit["operation"] != creation["operation"]
    rows = await native.rows()
    assert (
        SCOPE,
        "create_board",
        entry.entry_id + ":" + creation["operation"],
        native.creator.id,
    ) in rows
    assert (
        SCOPE,
        "edit_board",
        entry.entry_id + ":" + edit["operation"],
        native.reviewer.id,
    ) in rows
    assert len(rows) == 2


async def test_native_remove_runs_after_registry_removal_and_removes_future_schedule(native):
    entry = await native.create(native.creator)
    await native.add_future_schedule(entry)
    observed = []

    async def hook(hass, removed):
        observed.append(hass.config_entries.async_get_entry(removed.entry_id))
        await async_remove_entry(hass, removed)

    with (
        requesting(native.reviewer),
        patch("custom_components.vestahome.async_remove_entry", side_effect=hook),
    ):
        result = await native.hass.config_entries.async_remove(entry.entry_id)
        await native.hass.async_block_till_done()
    assert not result["require_restart"] and observed == [None]
    rows = [row for row in await native.rows() if row[1] == "delete_board"]
    assert len(rows) == 1 and rows[0][3] == native.reviewer.id
    assert not (await native.owner.service._call(native.owner.service._schedules.snapshot))[
        "entries"
    ]
    assert not native.hass.config_entries.async_entries(DOMAIN)


async def test_removal_metadata_fault_recovers_original_receipt_after_worker_reopen(native, caplog):
    entry = await native.create(native.creator)
    await native.add_future_schedule(entry)
    with (
        requesting(native.reviewer),
        patch.object(
            native.owner.service.attribution_store,
            "record",
            side_effect=LibraryStorageError("attribution_unavailable"),
        ),
    ):
        await native.hass.config_entries.async_remove(entry.entry_id)
        await native.hass.async_block_till_done()
    assert native.hass.config_entries.async_get_entry(entry.entry_id) is None
    assert native.owner.service.state == "failed"
    with pytest.raises(LibraryStorageError, match="library_not_ready"):
        await native.owner.service._call(native.owner.service._schedules.snapshot)
    assert not (await native.hass.async_add_executor_job(native.owner.service._schedules.snapshot))[
        "entries"
    ]
    receipts = await native.hass.async_add_executor_job(native.owner.native_removals.snapshot)
    stamp = receipts["entries"][entry.entry_id]
    assert stamp["actor"] == native.reviewer.id
    with requesting(native.creator):
        await native.reopen_library()
    assert (
        SCOPE,
        "delete_board",
        entry.entry_id + ":" + stamp["operation"],
        native.reviewer.id,
    ) in await native.rows()
    assert DATA["api_key"] not in caplog.text


async def test_combined_editor_failure_and_other_admin_recovery_keep_original_actor(native):
    entry = await native.create(native.creator, virtual=True)
    original = dict(entry.data)
    before = (await native.command(native.creator))["result"]
    edit = draft(before)
    edit["native_after"][0]["name"] = "Synthetic renamed"
    with patch.object(
        native.owner.service.attribution_store,
        "record",
        side_effect=LibraryStorageError("attribution_unavailable"),
    ):
        result = await native.command(native.creator, "save", edit)
    assert not result["success"]
    settings_owner = native.hass.data[SETTINGS_KEY]
    journal = settings_owner.management.transaction.journal
    pending = await native.hass.async_add_executor_job(journal.load)
    assert not pending.completed and pending.actor_id == native.creator.id
    assert entry.title == "Synthetic renamed" and dict(entry.data) == original
    review = (await native.command(native.reviewer))["result"]
    assert review["recovery"]["can_finish"]
    result = await native.command(
        native.reviewer, "finish", {"baseline": review["baseline"], "confirm": True}
    )
    assert result["success"] and result["result"]["recovery"] is None
    completed = await native.hass.async_add_executor_job(journal.load)
    assert completed.completed and completed.actor_id == native.creator.id
    assert {row[3] for row in await native.rows() if row[1] == "edit_board"} == {native.creator.id}


async def test_actual_admin_dispatch_rejects_nonadmin_before_metadata_mutation(native):
    await native.create(native.creator, virtual=True)
    before = await native.rows()
    reply = await native.command(native.nonadmin)
    assert not reply["success"] and reply["error"]["code"] == "unauthorized"
    assert await native.rows() == before
    assert current_request.get() is None


async def test_corrupt_actor_store_blocks_reload_before_any_provider_read(native, caplog):
    entry = await native.create(native.creator)
    path = native.owner.service.attribution_store.path

    def damage():
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("PRAGMA user_version=99")
        return path.read_bytes()

    before = await native.hass.async_add_executor_job(damage)
    with patch("custom_components.vestahome.coordinator.async_verify_connection") as read:
        assert not await native.hass.config_entries.async_reload(entry.entry_id)
        await native.hass.async_block_till_done()
        read.assert_not_awaited()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert await native.hass.async_add_executor_job(path.read_bytes) == before
    assert DATA["api_key"] not in caplog.text
