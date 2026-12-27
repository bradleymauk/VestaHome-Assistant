"""Isolated actual HA auth/coordinator integration; never the owner's HA or board."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from custom_components.vestahome import async_setup
from custom_components.vestahome.domain.history import HistoryRecord, HistorySummary
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_websocket import COMMAND, LEASE
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.websocket import GET_COMMAND, SEND_COMMAND
from tests.ha.test_websocket import dispatch
from tests.ha.test_websocket import loaded as loaded
from tests.ha.ws_helpers import connection, drain_registry_changes


async def request(hass, payload, *, admin=True):
    client, responses = connection(hass, admin=admin)
    return await dispatch(
        hass, client, responses, {"id": 1, "type": COMMAND, "payload": json.dumps(payload)}
    )


async def test_admin_first_use_and_bounded_history_reads_without_board(hass, tmp_path):
    assert await async_setup(hass, {})
    # Exercise explicit first use separately from the already registered Note store.
    path = tmp_path / "publication.sqlite3"
    with patch.object(hass.data[DATA_KEY].service, "_history", HistoryInstallation(path)):
        denied = await request(hass, {"op": "initialize", "confirm": True}, admin=False)
        assert denied["error"]["code"] == "unauthorized"
        assert not await hass.async_add_executor_job(path.exists)
        result = await request(hass, {"op": "initialize", "confirm": True})
        assert result["success"]
        page = json.loads(result["result"]["payload"])
        assert page["revision"] == "0" and page["entries"] == []
        refused = await request(hass, {"op": "append", "message": "private"})
        assert refused["error"]["code"] == "invalid_history_request"
        assert "private" not in str(refused)


async def test_deletion_requires_admin_and_history_upgrade_is_retired(hass):
    assert await async_setup(hass, {})
    result = await request(hass, {"op": "list"})
    page = json.loads(result["result"]["payload"])
    assert page["schema_version"] == 5
    assert page["revision"] == "0" and page["entries"] == []
    duplicate = await request(hass, {"op": "initialize", "confirm": True})
    assert duplicate["error"]["code"] == "history_already_exists"
    base = {"store_id": page["store_id"], "revision": "0", "confirm": True}
    operation = base | {
        "op": "delete",
        "operation_id": "00000000-0000-0000-0000-000000000997",
        "identities": ["00000000-0000-0000-0000-000000000998"],
    }
    denied = await request(hass, operation, admin=False)
    assert denied["error"]["code"] == "unauthorized"
    malformed = await request(hass, operation | {"confirm": 1})
    assert malformed["error"]["code"] == "invalid_history_request"
    retired = await request(hass, base | {"op": "upgrade"})
    assert retired["error"]["code"] == "invalid_history_request"
    unchanged = json.loads((await request(hass, {"op": "list"}))["result"]["payload"])
    assert unchanged == page


async def test_physical_ack_records_once_without_replacing_observed_current(hass, loaded):
    target = LogicalMessage([["A"] * 22 for _ in range(6)])
    coordinator = loaded.runtime_data
    with (
        patch("custom_components.vestahome.coordinator.async_publish_message") as send,
        patch.object(coordinator, "_wait_for_readback", side_effect=asyncio.CancelledError),
    ):
        client, responses = connection(hass)
        result = await dispatch(
            hass,
            client,
            responses,
            {
                "id": 1,
                "type": SEND_COMMAND,
                "operation": str(uuid4()),
                "entry_id": loaded.entry_id,
                "message": target.to_json(),
            },
        )
        assert result["success"] and result["result"]["publish_status"] == "acknowledged"
        send.assert_awaited_once()
    page = json.loads((await request(hass, {"op": "list"}))["result"]["payload"])
    assert len(page["entries"]) == 1 and page["entries"][0]["source"] == "physical"
    assert coordinator.data == LogicalMessage.blank()
    assert coordinator.history_status == "saved"


@pytest.mark.parametrize("corrupt", [False, True])
async def test_history_capture_keeps_actual_ack_and_never_retries_post(hass, loaded, corrupt):
    # Keep startup metadata from claiming the writer intended for the corruption probe.
    await drain_registry_changes(hass)
    assert hass.data[DATA_KEY].service.state == "ready"
    coordinator = loaded.runtime_data
    path = Path(hass.config.path("vestahome", "publication.sqlite3"))
    invalid = b"synthetic invalid History store"
    operation = str(uuid4())
    if corrupt:
        await hass.async_add_executor_job(path.write_bytes, invalid)
    with (
        patch("custom_components.vestahome.coordinator.async_publish_message") as send,
        patch.object(coordinator, "_wait_for_readback", side_effect=asyncio.CancelledError),
    ):
        client, responses = connection(hass)
        result = await dispatch(
            hass,
            client,
            responses,
            {
                "id": 1,
                "type": SEND_COMMAND,
                "operation": operation,
                "entry_id": loaded.entry_id,
                "message": LogicalMessage.blank().to_json(),
            },
        )
        # A fresh connection checks the same original without issuing another send.
        reader, replies = connection(hass)
        original = await dispatch(
            hass,
            reader,
            replies,
            {"id": 1, "type": GET_COMMAND, "entry_id": loaded.entry_id, "operation": operation},
        )
        if corrupt:
            assert not result["success"]
            assert not original["success"] and original["error"]["code"] == "original_unavailable"
            send.assert_not_awaited()
        else:
            assert result["success"] and coordinator.publish_status == "acknowledged"
            assert coordinator.history_status == "saved"
            assert original["success"] and original["result"]["operation"] == operation
            assert original["result"]["state"] == "published"
            send.assert_awaited_once()
    # HistoryError closes publication admission without poisoning the Library worker.
    assert hass.data[DATA_KEY].service.state == "ready"
    if corrupt:
        assert await hass.async_add_executor_job(path.read_bytes) == invalid
    else:
        page = json.loads((await request(hass, {"op": "list"}))["result"]["payload"])
        assert len(page["entries"]) == 1


@pytest.mark.parametrize("mode", ["disconnect", "revoke", "replace"])
async def test_pending_history_reply_is_fenced_by_connection_admin_and_owner(hass, mode):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(_payload, *, before_commit):
        entered.set()
        await release.wait()
        return '{"private":"synthetic history content"}'

    client, responses = connection(hass)
    with patch.object(owner.service, "async_history_request", side_effect=held):
        client.async_handle({"id": 1, "type": COMMAND, "payload": '{"op":"list"}'})
        await asyncio.wait_for(entered.wait(), 2)
        if mode == "disconnect":
            client.subscriptions[LEASE]()
        elif mode == "revoke":
            client.user = SimpleNamespace(is_admin=False)
        else:
            hass.data[DATA_KEY] = object()
        release.set()
        await hass.async_block_till_done()
    if mode == "disconnect":
        assert responses == []
    else:
        assert responses[0]["error"]["code"] == (
            "unauthorized" if mode == "revoke" else "library_closed"
        )
    assert "synthetic history content" not in str(responses)
    hass.data[DATA_KEY] = owner


@pytest.mark.parametrize("mode", ["disconnect", "revoke", "replace"])
async def test_committed_deletion_lost_reply_reconciles_only_original_request(hass, mode):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    record = HistoryRecord(
        HistorySummary(
            str(uuid4()), "synthetic", "Synthetic target", "physical", "2026-10-18T12:00:00Z"
        ),
        LogicalMessage.blank(),
    )
    state = await owner.service.async_record_history(record, PublishStatus.ACKNOWLEDGED)
    payload = {
        "op": "delete",
        "store_id": state.store_id,
        "revision": "1",
        "operation_id": str(uuid4()),
        "identities": [record.summary.identity],
        "confirm": True,
    }
    entered, release = asyncio.Event(), asyncio.Event()
    original_request = owner.service.async_history_request

    async def committed_then_held(value, *, before_commit):
        result = await original_request(value, before_commit=before_commit)
        entered.set()
        await release.wait()
        return result

    client, responses = connection(hass)
    original_user = client.user
    try:
        with patch.object(owner.service, "async_history_request", side_effect=committed_then_held):
            client.async_handle({"id": 1, "type": COMMAND, "payload": json.dumps(payload)})
            await asyncio.wait_for(entered.wait(), 2)
            if mode == "disconnect":
                client.subscriptions[LEASE]()
            elif mode == "revoke":
                client.user = SimpleNamespace(is_admin=False)
            else:
                hass.data[DATA_KEY] = object()
            release.set()
            await hass.async_block_till_done()
        if mode == "disconnect":
            assert responses == []
        else:
            assert responses[0]["error"]["code"] == (
                "unauthorized" if mode == "revoke" else "library_closed"
            )
    finally:
        release.set()
        hass.data[DATA_KEY] = owner
        client.user = original_user
    replay = await request(hass, payload)
    assert replay["success"]
    page = json.loads(replay["result"]["payload"])
    assert page["revision"] == "2" and page["entries"] == []
    assert page["deletion"] == {
        "operation_id": payload["operation_id"],
        "revision": "2",
        "deleted_count": 1,
    }
    assert (await owner.service.async_get_playground()).revision == 0


async def test_active_observations_capture_once_but_passive_reads_and_first_view_stay_quiet(
    hass, loaded
):
    initial = await request(hass, {"op": "list"})
    assert json.loads(initial["result"]["payload"])["entries"] == []
    coordinator = loaded.runtime_data
    blank = LogicalMessage.blank()
    changed = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))
    remove = coordinator.async_add_presentation_listener(lambda: None, lambda: None)
    try:
        with (
            patch(
                "custom_components.vestahome.coordinator.async_verify_connection",
                side_effect=[blank, changed, changed],
            ),
            patch("custom_components.vestahome.coordinator.async_publish_message") as send,
        ):
            await coordinator.async_refresh()
            await coordinator.async_refresh()
            await coordinator.async_refresh()
            send.assert_not_awaited()
    finally:
        remove()
    with patch(
        "custom_components.vestahome.coordinator.async_verify_connection", return_value=blank
    ):
        await coordinator.async_refresh()
    page = json.loads((await request(hass, {"op": "list"}))["result"]["payload"])
    assert len(page["entries"]) == 1 and page["entries"][0]["source"] == "observed"
