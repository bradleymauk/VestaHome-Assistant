"""Cached private board reads/streams through HA dispatch with synthetic state."""

import asyncio
import json
from unittest.mock import patch

import pytest
from homeassistant.components.websocket_api import async_register_command
from homeassistant.components.websocket_api.commands import handle_unsubscribe_events
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import CannotConnect, DeliveryUncertain
from custom_components.vestahome.websocket import GET_COMMAND, SUBSCRIBE_COMMAND
from tests.ha.ws_helpers import connection

BLANK = LogicalMessage.blank()
TARGET = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))
VERIFY = "custom_components.vestahome.coordinator.async_verify_connection"
SEND = "custom_components.vestahome.coordinator.async_publish_message"


@pytest.fixture
async def loaded(hass):
    entry = MockConfigEntry(
        domain="vestahome",
        data={"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-private-key"},
        pref_disable_polling=True,
    )
    entry.add_to_hass(hass)
    with patch(VERIFY, return_value=BLANK):
        assert await hass.config_entries.async_setup(entry.entry_id)
    yield entry
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)


def command(entry, kind, message_id=1):
    return {"id": message_id, "type": kind, "entry_id": entry.entry_id}


def subscribe(hass, entry):
    client, replies = connection(hass)
    client.async_handle(command(entry, SUBSCRIBE_COMMAND))
    assert replies[0]["success"]
    assert replies[1]["type"] == "event"
    return client, replies


def state(replies):
    return replies[-1]["event"]["state"]


async def test_cached_get_is_complete_private_and_does_not_read_or_send(hass, loaded):
    client, replies = connection(hass)
    with patch(VERIFY) as read, patch(SEND) as send:
        client.async_handle(command(loaded, GET_COMMAND))
    result = replies[0]["result"]
    assert LogicalMessage.from_json(json.dumps(result["current"])) == BLANK
    assert result["read_success"] and not result["stale"]
    assert result["last_observed_at"] is not None
    assert set(result) == {
        "current",
        "read_success",
        "stale",
        "last_observed_at",
        "publish_status",
        "readback_status",
        "history_status",
    }
    assert "synthetic-private-key" not in str(result)
    assert "synthetic.invalid" not in str(result)
    read.assert_not_called()
    send.assert_not_called()


@pytest.mark.parametrize("kind", [GET_COMMAND, SUBSCRIBE_COMMAND])
async def test_non_admin_cannot_get_content_or_attach(hass, loaded, kind):
    client, replies = connection(hass, admin=False)
    client.async_handle(command(loaded, kind))
    assert replies[0]["error"]["code"] == "unauthorized"
    assert not client.subscriptions
    assert not loaded.runtime_data._presentation_listeners


@pytest.mark.parametrize("kind", [GET_COMMAND, SUBSCRIBE_COMMAND])
@pytest.mark.parametrize("entry_id", [None, "", 7, "x" * 129, "missing"])
async def test_invalid_target_has_no_content_or_subscription(hass, loaded, kind, entry_id):
    client, replies = connection(hass)
    client.async_handle({**command(loaded, kind), "entry_id": entry_id})
    assert replies[0]["error"]["code"] == "board_unavailable"
    assert "current" not in str(replies)
    assert not client.subscriptions


async def test_subscribe_ack_precedes_initial_snapshot_without_network(hass, loaded):
    with patch(VERIFY) as read, patch(SEND) as send:
        client, replies = subscribe(hass, loaded)
        assert replies[1]["event"]["sequence"] == 1
        assert LogicalMessage.from_json(json.dumps(state(replies)["current"])) == BLANK
        assert "websocket" in set(loaded.runtime_data.async_contexts())
        read.assert_not_called()
        send.assert_not_called()
        client.async_handle_close()
    assert not loaded.runtime_data._presentation_listeners
    assert "websocket" not in set(loaded.runtime_data.async_contexts())


async def test_changed_failed_and_recovered_read_retains_last_good_content(hass, loaded):
    client, replies = subscribe(hass, loaded)
    coordinator = loaded.runtime_data
    try:
        with patch(VERIFY, return_value=TARGET):
            await coordinator.async_refresh()
        assert LogicalMessage.from_json(json.dumps(state(replies)["current"])) == TARGET
        observed_at = state(replies)["last_observed_at"]
        with patch(VERIFY, side_effect=CannotConnect()):
            await coordinator.async_refresh()
        assert state(replies)["stale"] and not state(replies)["read_success"]
        assert state(replies)["last_observed_at"] == observed_at
        assert LogicalMessage.from_json(json.dumps(state(replies)["current"])) == TARGET
        with patch(VERIFY, return_value=TARGET):
            await coordinator.async_refresh()
        assert not state(replies)["stale"]
        sequences = [r["event"]["sequence"] for r in replies if r["type"] == "event"]
        assert sequences == list(range(1, len(sequences) + 1))
    finally:
        client.async_handle_close()


async def test_sending_ack_and_readback_are_distinct_from_current(hass, loaded):
    client, replies = subscribe(hass, loaded)
    coordinator = loaded.runtime_data
    started, release, settle = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def send(*args, **kwargs):
        started.set()
        await release.wait()

    async def wait():
        await settle.wait()

    with (
        patch(SEND, side_effect=send),
        patch.object(coordinator, "_wait_for_readback", side_effect=wait),
        patch(VERIFY, return_value=TARGET),
    ):
        task = asyncio.create_task(coordinator.async_publish(TARGET))
        try:
            await asyncio.wait_for(started.wait(), 2)
            assert state(replies)["publish_status"] == "sending"
            release.set()
            await task
            assert state(replies)["publish_status"] == "acknowledged"
            assert state(replies)["readback_status"] == "pending"
            assert LogicalMessage.from_json(json.dumps(state(replies)["current"])) == BLANK
            verification = coordinator._verification_task
            settle.set()
            await verification
            assert state(replies)["readback_status"] == "matched"
            assert LogicalMessage.from_json(json.dumps(state(replies)["current"])) == TARGET
        finally:
            release.set()
            settle.set()
            client.async_handle_close()
            await coordinator.async_shutdown()
            await asyncio.gather(task, return_exceptions=True)


async def test_uncertain_send_status_is_reported_without_changing_current(hass, loaded):
    client, replies = subscribe(hass, loaded)
    try:
        with patch(SEND, side_effect=DeliveryUncertain()):
            with pytest.raises(DeliveryUncertain):
                await loaded.runtime_data.async_publish(TARGET)
        assert state(replies)["publish_status"] == "delivery_uncertain"
        assert LogicalMessage.from_json(json.dumps(state(replies)["current"])) == BLANK
    finally:
        client.async_handle_close()


async def test_native_unsubscribe_detaches_and_queued_callback_is_inert(hass, loaded):
    client, replies = subscribe(hass, loaded)
    subscription = client.subscriptions[1]
    async_register_command(hass, handle_unsubscribe_events)
    client.async_handle({"id": 2, "type": "unsubscribe_events", "subscription": 1})
    count = len(replies)
    subscription.update()
    subscription()
    loaded.runtime_data._notify_presentation()
    assert len(replies) == count
    assert not client.subscriptions
    assert not loaded.runtime_data._presentation_listeners


async def test_unload_closes_stream_and_replacement_cannot_publish_to_it(hass, loaded):
    client, replies = subscribe(hass, loaded)
    old = loaded.runtime_data
    subscription = client.subscriptions[1]
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert replies[-1]["event"] == {"closed": True, "code": "board_unavailable"}
    assert not old._presentation_listeners
    assert not client.subscriptions
    count = len(replies)
    with patch(VERIFY, return_value=TARGET):
        assert await hass.config_entries.async_setup(loaded.entry_id)
    subscription.update()
    loaded.runtime_data._notify_presentation()
    old._notify_presentation()
    assert len(replies) == count
    client.async_handle_close()


async def test_admin_revocation_stops_content_events(hass, loaded):
    client, replies = subscribe(hass, loaded)
    client.user.is_admin = False
    loaded.runtime_data._notify_presentation()
    assert replies[-1]["event"] == {"closed": True, "code": "unauthorized"}
    assert not client.subscriptions
    assert not loaded.runtime_data._presentation_listeners


async def test_connection_subscription_budget_and_disconnect_cleanup(hass, loaded):
    client, replies = connection(hass)
    for message_id in range(1, 18):
        client.async_handle(command(loaded, SUBSCRIBE_COMMAND, message_id))
    assert replies[-1]["error"]["code"] == "subscription_limit"
    assert len(client.subscriptions) == 16
    assert len(loaded.runtime_data._presentation_listeners) == 16
    client.async_handle_close()
    assert not loaded.runtime_data._presentation_listeners


async def test_duplicate_state_notifications_are_suppressed(hass, loaded):
    client, replies = subscribe(hass, loaded)
    count = len(replies)
    loaded.runtime_data._notify_presentation()
    loaded.runtime_data._notify_presentation()
    assert len(replies) == count
    client.async_handle_close()


async def test_per_entry_budget_spans_connections_and_cleanup_releases_capacity(hass, loaded):
    clients = []
    try:
        for _ in range(4):
            client, _ = connection(hass)
            clients.append(client)
            for message_id in range(1, 17):
                client.async_handle(command(loaded, SUBSCRIBE_COMMAND, message_id))
        extra, replies = connection(hass)
        clients.append(extra)
        extra.async_handle(command(loaded, SUBSCRIBE_COMMAND))
        assert replies[-1]["error"]["code"] == "subscription_limit"
        assert len(loaded.runtime_data._presentation_listeners) == 64
        clients[0].async_handle_close()
        extra.async_handle(command(loaded, SUBSCRIBE_COMMAND, 2))
        assert replies[-1]["type"] == "event"
    finally:
        for client in clients:
            client.async_handle_close()
    assert not loaded.runtime_data._presentation_listeners


async def test_superseded_late_read_cannot_stream_content_or_timestamp(hass, loaded):
    client, replies = subscribe(hass, loaded)
    coordinator = loaded.runtime_data
    observed_at = state(replies)["last_observed_at"]
    started, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def read(*args, product):
        started.set()
        try:
            await release.wait()
        except asyncio.CancelledError:
            cancelled.set()
            await release.wait()
        return TARGET

    with patch(VERIFY, side_effect=read), patch(SEND):
        refresh = asyncio.create_task(coordinator.async_refresh())
        await asyncio.wait_for(started.wait(), 2)
        publication = asyncio.create_task(coordinator.async_publish(TARGET))
        try:
            await asyncio.wait_for(cancelled.wait(), 2)
            release.set()
            await refresh
            await publication
            for reply in replies[1:]:
                event = reply["event"]
                assert event["state"]["last_observed_at"] == observed_at
                assert LogicalMessage.from_json(json.dumps(event["state"]["current"])) == BLANK
                assert event["state"]["read_success"]
        finally:
            release.set()
            client.async_handle_close()
            await coordinator.async_shutdown()
            await asyncio.gather(refresh, publication, return_exceptions=True)
