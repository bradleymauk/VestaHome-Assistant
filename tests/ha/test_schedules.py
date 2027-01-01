"""Auth/runtime acceptance for isolated Linux HA, never a live board."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from custom_components.vestahome import async_setup
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.schedule_websocket import LEASE
from tests.ha.test_websocket import dispatch
from tests.ha.test_websocket import loaded as loaded
from tests.ha.ws_helpers import connection


async def request(hass, payload, *, admin=True):
    client, responses = connection(hass, admin=admin)
    return await dispatch(
        hass,
        client,
        responses,
        {"id": 1, "type": "vestahome/schedules", "payload": json.dumps(payload)},
    )


async def test_schedule_first_use_requires_admin_and_browsing_never_creates(hass, tmp_path):
    assert await async_setup(hass, {})
    # Note setup registers the installed ledger. Use a separate empty store for first use.
    path = tmp_path / "publication.sqlite3"
    with patch.object(hass.data[DATA_KEY].service, "_schedules", ScheduleStore(path)):
        response = await request(hass, {"op": "list"})
        assert json.loads(response["result"]["payload"]) == {"state": "uninitialized"}
        refused = await request(hass, {"op": "initialize", "confirm": True}, admin=False)
        assert refused["error"]["code"] == "unauthorized"
        assert not await hass.async_add_executor_job(path.exists)
        initialized = await request(hass, {"op": "initialize", "confirm": True})
        assert json.loads(initialized["result"]["payload"])["entries"] == []
        malformed = await request(hass, {"op": "initialize", "confirm": 1})
        assert malformed["error"]["code"] == "invalid_schedule_request"


async def test_create_never_sends_and_explicit_manual_original_never_replays(hass, loaded):
    owner = hass.data[DATA_KEY]
    page = json.loads((await request(hass, {"op": "list"}))["result"]["payload"])
    assert page["state"] == "ready" and page["generation"] == "0" and page["entries"] == []
    initialized = await request(hass, {"op": "initialize", "confirm": True})
    assert json.loads(initialized["result"]["payload"]) == page
    future = (
        (datetime.now(UTC) + timedelta(minutes=10))
        .astimezone(ZoneInfo(hass.config.time_zone))
        .replace(tzinfo=None)
        .isoformat(timespec="minutes")
    )
    payload = {
        "op": "create",
        "store_id": page["store_id"],
        "generation": page["generation"],
        "request_id": str(uuid4()),
        "id": str(uuid4()),
        "definition": {
            "target_id": loaded.entry_id,
            "local": future,
            "repeat": "once",
            "message": json.loads(LogicalMessage.blank().to_json()),
            "options": {},
        },
    }
    with (
        patch("custom_components.vestahome.coordinator.async_publish_message") as send,
        patch.object(loaded.runtime_data, "_wait_for_readback", side_effect=asyncio.CancelledError),
    ):
        created = await request(hass, payload)
        assert created["success"]
        send.assert_not_awaited()
        page = json.loads(created["result"]["payload"])
        entry = page["entries"][0]
        run = {
            "op": "publish_now",
            "store_id": page["store_id"],
            "generation": page["generation"],
            "request_id": str(uuid4()),
            "id": entry["id"],
            "revision": entry["revision"],
            "override_quiet": False,
            "confirm": True,
        }
        assert (await request(hass, run))["success"]
        assert (await request(hass, run))["success"]
        send.assert_awaited_once()
    assert owner.service.state == "ready"


@pytest.mark.parametrize("mode", ["disconnect", "revoke", "replace"])
async def test_schedule_reply_fences_connection_admin_and_owner(hass, mode):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(*_args, **_kwargs):
        entered.set()
        await release.wait()
        return '{"state":"uninitialized"}'

    client, responses = connection(hass)
    with patch.object(owner.service, "async_schedule_request", side_effect=held):
        client.async_handle({"id": 1, "type": "vestahome/schedules", "payload": '{"op":"list"}'})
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
            "unauthorized" if mode == "revoke" else "schedules_unavailable"
        )


@pytest.mark.parametrize("mode", ["disconnect", "revoke", "owner", "runtime", "shutdown"])
async def test_manual_schedule_dispatch_rechecks_authority_after_wait(hass, loaded, mode):
    """HA registration/decorators plus the real adapter's dispatch callback."""
    owner = hass.data[DATA_KEY]
    scheduler = owner.scheduler
    entered, release = asyncio.Event(), asyncio.Event()
    dispatched = []

    async def held(_payload, *, admission, publisher, target_commit):
        assert target_commit is None  # This request uses the installation journal.
        entered.set()
        await release.wait()
        admission()
        dispatched.append(True)
        return "{}"

    client, responses = connection(hass)
    payload = {
        "op": "publish_now",
        "store_id": str(uuid4()),
        "generation": "1",
        "request_id": str(uuid4()),
        "id": str(uuid4()),
        "revision": 1,
        "confirm": True,
        "override_quiet": False,
    }
    with patch.object(scheduler, "manual", side_effect=held):
        client.async_handle(
            {"id": 1, "type": "vestahome/schedules", "payload": json.dumps(payload)}
        )
        try:
            await asyncio.wait_for(entered.wait(), 2)
            if mode == "disconnect":
                client.subscriptions[LEASE]()
            elif mode == "revoke":
                client.user = SimpleNamespace(is_admin=False)
            elif mode == "owner":
                hass.data[DATA_KEY] = object()
            elif mode == "runtime":
                owner.scheduler = SimpleNamespace(closed=False)
            else:
                scheduler.closed = True
            release.set()
            await hass.async_block_till_done()
            assert dispatched == []
            assert len(responses) == (0 if mode == "disconnect" else 1)
        finally:
            release.set()
            hass.data[DATA_KEY] = owner
            owner.scheduler = scheduler
