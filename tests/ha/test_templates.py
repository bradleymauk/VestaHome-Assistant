"""Authored installed Templates auth/lifecycle checks; isolated Linux only."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from custom_components.vestahome import async_setup
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.template_websocket import COMMAND, LEASE
from tests.ha.test_websocket import dispatch
from tests.ha.ws_helpers import connection


async def request(hass, payload, *, admin=True):
    client, responses = connection(hass, admin=admin)
    return await dispatch(
        hass, client, responses, {"id": 1, "type": COMMAND, "payload": json.dumps(payload)}
    )


async def test_templates_are_admin_only_and_browse_does_not_initialize(hass):
    assert await async_setup(hass, {})
    denied = await request(hass, {"op": "initialize"}, admin=False)
    assert denied["error"]["code"] == "unauthorized"
    denied_mixed = await request(hass, {"op": "mixed_prepare", "arguments": {}}, admin=False)
    assert denied_mixed["error"]["code"] == "unauthorized"
    result = await request(hass, {"op": "status"})
    state = json.loads(result["result"]["payload"])
    assert state["state"] == "uninitialized" and len(state["catalog"]) == 4
    malformed = await request(hass, {"op": "status", "source": "private"})
    assert not malformed["success"] and "private" not in str(malformed)


async def test_template_lifecycle_uses_exact_store_generation_and_purge_confirmation(hass):
    assert await async_setup(hass, {})
    result = await request(hass, {"op": "initialize"})
    state = json.loads(result["result"]["payload"])
    base = {
        "store_id": state["store_id"],
        "generation": "0",
        "request_id": str(uuid4()),
        "identities": ["warm-welcome"],
    }
    hidden = await request(hass, {"op": "hide", **base})
    assert hidden["success"]
    assert (await request(hass, {"op": "hide", **base})) == hidden
    purge = {"op": "purge", **base, "generation": "1", "request_id": str(uuid4())}
    refused = await request(hass, purge)
    assert refused["error"]["code"] == "template_confirmation_required"
    assert (await request(hass, purge | {"confirm": True}))["success"]


@pytest.mark.parametrize("mode", ["disconnect", "revoke", "replace"])
@pytest.mark.parametrize("operation", ["status", "mixed_execute", "mixed_reconcile"])
async def test_template_reply_never_survives_connection_admin_or_owner_change(
    hass, mode, operation
):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(_call, **_options):
        entered.set()
        await release.wait()
        return '{"parameters":"synthetic private fields"}'

    client, responses = connection(hass)
    try:
        with patch.object(owner.connected_library, "_call", side_effect=held):
            client.async_handle(
                {"id": 1, "type": COMMAND, "payload": json.dumps({"op": operation})}
            )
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
        assert "synthetic private fields" not in str(responses)
    finally:
        release.set()
        hass.data[DATA_KEY] = owner
