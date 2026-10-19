"""Isolated actual HA auth/coordinator integration; never the owner's HA or board."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from custom_components.vestahome import async_setup
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.history_websocket import COMMAND, LEASE
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.websocket import SEND_COMMAND
from tests_ha.test_websocket import dispatch
from tests_ha.test_websocket import loaded as loaded
from tests_ha.ws_helpers import connection


async def request(hass, payload, *, admin=True):
    client, responses = connection(hass, admin=admin)
    return await dispatch(
        hass, client, responses, {"id": 1, "type": COMMAND, "payload": json.dumps(payload)}
    )


async def test_admin_first_use_and_bounded_history_reads_without_board(hass):
    assert await async_setup(hass, {})
    denied = await request(hass, {"op": "initialize", "confirm": True}, admin=False)
    assert denied["error"]["code"] == "unauthorized"
    result = await request(hass, {"op": "initialize", "confirm": True})
    assert result["success"]
    page = json.loads(result["result"]["payload"])
    assert page["revision"] == "0" and page["entries"] == []
    refused = await request(hass, {"op": "append", "message": "private"})
    assert refused["error"]["code"] == "invalid_history_request"
    assert "private" not in str(refused)


async def test_physical_ack_records_once_without_replacing_observed_current(hass, loaded):
    await request(hass, {"op": "initialize", "confirm": True})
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


async def test_missing_history_does_not_turn_actual_ack_into_failed_or_retry_post(hass, loaded):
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
                "entry_id": loaded.entry_id,
                "message": LogicalMessage.blank().to_json(),
            },
        )
        assert result["success"] and coordinator.publish_status == "acknowledged"
        assert coordinator.history_status == "failed"
        send.assert_awaited_once()
    assert hass.data[DATA_KEY].service.state == "ready"


@pytest.mark.parametrize("mode", ["disconnect", "revoke", "replace"])
async def test_pending_history_reply_is_fenced_by_connection_admin_and_owner(hass, mode):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(_payload):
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
