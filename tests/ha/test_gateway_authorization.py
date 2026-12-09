"""Real HA auth/callback objects in the isolated Linux lane, never a server."""

from unittest.mock import Mock

import pytest
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.auth.models import TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.core import is_callback

from custom_components.vestahome.gateway_authorization import (
    SCOPES,
    GatewayAuthorizationError,
    PairingAuthority,
)
from custom_components.vestahome.gateway_ha import async_bind_principal


@pytest.fixture
async def paired(hass):
    # ActiveConnection needs the command registry, but no command or HTTP/socket
    # server is registered/started by these identity-only tests.
    hass.data.setdefault("websocket_api", {})
    if await hass.auth.async_get_owner() is None:
        await hass.auth.async_create_user("Synthetic platform owner")
    user = await hass.auth.async_create_user("Synthetic gateway", group_ids=[GROUP_ID_ADMIN])
    assert not user.is_owner
    token = await hass.auth.async_create_refresh_token(
        user, client_name="Synthetic gateway", token_type=TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN
    )
    connection = ActiveConnection(Mock(), hass, lambda _: None, user, token, None)
    owner = object()
    principal = await async_bind_principal(hass, connection, owner, lambda value: value is owner)
    registry = PairingAuthority(owner)
    registry.approve(principal, "client-a", SCOPES, frozenset({"board-a"}))
    try:
        yield principal, registry, connection, token, owner
    finally:
        registry.close()
        principal.close()
        connection.async_handle_close()
        if hass.auth.async_get_refresh_token(token.id) is token:
            hass.auth.async_remove_refresh_token(token)


async def test_real_token_revocation_fences_captured_authority(hass, paired):
    principal, registry, _, token, _ = paired
    lease = registry.admit(principal, "client-a", "credential", "board-a")
    lease.check()
    hass.auth.async_remove_refresh_token(token)
    with pytest.raises(GatewayAuthorizationError):
        lease.check()


async def test_real_user_demotion_and_restore_do_not_revive_old_lease(hass, paired):
    principal, registry, _, token, _ = paired
    lease = registry.admit(principal, "client-a", "content")
    await hass.auth.async_update_user(token.user, group_ids=[])
    await hass.async_block_till_done()
    await hass.auth.async_update_user(token.user, group_ids=[GROUP_ID_ADMIN])
    await hass.async_block_till_done()
    assert token.user.is_admin
    with pytest.raises(GatewayAuthorizationError):
        lease.check()


async def test_real_connection_close_does_not_mutate_subscription_traversal(hass, paired):
    principal, registry, connection, _, _ = paired
    lease = registry.admit(principal, "client-a", "content")
    connection.async_handle_close()
    assert not connection.subscriptions
    with pytest.raises(GatewayAuthorizationError):
        lease.check()


async def test_same_user_other_real_token_and_tokenless_connection_are_not_paired(hass, paired):
    _, registry, _, original, owner = paired
    token = await hass.auth.async_create_refresh_token(
        original.user,
        client_name="Another synthetic client",
        token_type=TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN,
    )
    connection = ActiveConnection(Mock(), hass, lambda _: None, original.user, token, None)
    principal = None
    try:
        principal = await async_bind_principal(
            hass, connection, owner, lambda value: value is owner
        )
        with pytest.raises(GatewayAuthorizationError):
            registry.admit(principal, "client-a", "content")
        connection.refresh_token_id = None
        with pytest.raises(GatewayAuthorizationError):
            await async_bind_principal(hass, connection, owner, lambda value: value is owner)
    finally:
        if principal is not None:
            principal.close()
        connection.async_handle_close()
        hass.auth.async_remove_refresh_token(token)


async def test_user_listener_adapter_marks_actual_ha_event_callbacks(hass, paired, monkeypatch):
    _, _, connection, _, owner = paired
    captured = []
    bus_type = type(hass.bus)
    original = bus_type.async_listen

    def listen(bus, event_type, listener, *args, **kwargs):
        if bus is hass.bus:
            captured.append(listener)
        return original(bus, event_type, listener, *args, **kwargs)

    monkeypatch.setattr(bus_type, "async_listen", listen)
    principal = await async_bind_principal(hass, connection, owner, lambda value: value is owner)
    try:
        assert len(captured) == 2
        assert all(is_callback(listener) for listener in captured)
    finally:
        principal.close()
