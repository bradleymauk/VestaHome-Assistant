"""HA fixtures always use the harness's unique temporary config directory."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.auth.const import GROUP_ID_ADMIN


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Admit only the checked-out custom integration, never a real HA install."""


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir


@pytest.fixture(autouse=True)
def native_http_transport(monkeypatch):
    """Calendar's real HTTP dependency may register routes, never bind sockets.

    The separate HTTP gate tests actual loopback transport. This socket-denied
    native lane keeps service/entity/auth lifecycle real with only server I/O
    replaced, rather than faking calendar setup or admitting network access.
    """
    from homeassistant.components.http.server import HomeAssistantHTTP

    server = SimpleNamespace(start_serving=AsyncMock(), close=Mock())
    monkeypatch.setattr(HomeAssistantHTTP, "_async_create_server", AsyncMock(return_value=server))


@pytest.fixture(autouse=True)
async def native_command_principals(native_test_storage, hass):
    """Use HA auth storage in the harness temp tree, never real credentials."""
    principals = {}
    # HA makes its first user the installation owner. An owner remains admin
    # after group removal, so use a separate owner before the demotable principal.
    await hass.auth.async_create_user("Synthetic installation owner")
    for admin in (True, False):
        user = await hass.auth.async_create_user(
            "Synthetic administrator" if admin else "Synthetic viewer",
            group_ids=[GROUP_ID_ADMIN] if admin else [],
        )
        assert not user.is_owner
        token = await hass.auth.async_create_refresh_token(
            user, client_id="https://synthetic.invalid/"
        )
        principals[admin] = (user, token)
    hass.data["vestahome_test_principals"] = principals
    try:
        yield
    finally:
        for _user, token in principals.values():
            if hass.auth.async_get_refresh_token(token.id) is token:
                hass.auth.async_remove_refresh_token(token)


@pytest.fixture
def native_test_storage():
    """Allow a native fixture to select test storage before HA is created."""
