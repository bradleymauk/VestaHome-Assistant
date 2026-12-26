"""Actual HA decorators/auth/registry dispatch; synthetic harness, no devices."""

import asyncio

from homeassistant.helpers import area_registry

from custom_components.vestahome import async_setup
from custom_components.vestahome.library_host import DATA_KEY
from tests.ha.ws_helpers import connection


async def wait_replies(hass, replies, count):
    async with asyncio.timeout(2):
        while len(replies) < count:
            await hass.async_block_till_done()
            await asyncio.sleep(0)


async def test_normal_browser_observation_ack_coalescing_and_revoke_terminal(hass):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    host_listeners = set(owner.refresh_changes.listeners)
    client, replies = connection(hass)
    client.async_handle({"id": 1, "type": "vestahome/observe", "scopes": ["library"]})
    await wait_replies(hass, replies, 2)
    assert replies[0]["success"]
    assert replies[1]["event"] == {
        "version": 1,
        "subscription": 1,
        "sequence": "1",
        "scopes": ["library"],
    }
    assert len(owner.refresh_changes.listeners - host_listeners) == 1
    for _ in range(100):
        owner.refresh_changes.notify(("library",))
    await hass.async_block_till_done()
    assert len(replies) == 2
    client.async_handle(
        {"id": 2, "type": "vestahome/observe_ack", "subscription": 1, "sequence": "1"}
    )
    await wait_replies(hass, replies, 4)
    assert replies[-1]["event"]["sequence"] == "2"
    token = hass.auth.async_get_refresh_token(client.refresh_token_id)
    hass.auth.async_remove_refresh_token(token)
    await wait_replies(hass, replies, 5)
    assert replies[-1]["event"] == {
        "version": 1,
        "subscription": 1,
        "closed": True,
        "reason": "authority_changed",
    }
    assert owner.refresh_changes.listeners == host_listeners


async def test_real_area_registry_change_invalidates_board_metadata_only(hass):
    assert await async_setup(hass, {})
    client, replies = connection(hass)
    client.async_handle({"id": 1, "type": "vestahome/observe", "scopes": ["boards", "library"]})
    await wait_replies(hass, replies, 2)
    client.async_handle(
        {"id": 2, "type": "vestahome/observe_ack", "subscription": 1, "sequence": "1"}
    )
    await wait_replies(hass, replies, 3)
    registry = area_registry.async_get(hass)
    room = registry.async_create("Synthetic room")
    await wait_replies(hass, replies, 4)
    assert replies[-1]["event"]["scopes"] == ["boards"]
    assert "Synthetic room" not in str(replies)
    assert room.id not in str(replies)


async def test_observation_non_admin_and_private_unknown_fields_are_refused(hass):
    assert await async_setup(hass, {})
    client, replies = connection(hass, admin=False)
    client.async_handle({"id": 1, "type": "vestahome/observe", "scopes": ["library"]})
    await hass.async_block_till_done()
    assert replies[0]["error"]["code"] == "unauthorized"
    client, replies = connection(hass)
    client.async_handle(
        {"id": 1, "type": "vestahome/observe", "scopes": ["library"], "draft": "synthetic-private"}
    )
    await hass.async_block_till_done()
    assert replies[0]["error"]["code"] == "observation_unavailable"
    assert "synthetic-private" not in str(replies)
