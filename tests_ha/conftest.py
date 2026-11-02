"""HA fixtures always use the harness's unique temporary config directory."""

import pytest
from homeassistant.auth.const import GROUP_ID_ADMIN


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Admit only the checked-out custom integration, never a real HA install."""


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir


@pytest.fixture(autouse=True)
async def native_command_principals(hass):
    """Use HA auth storage in the harness temp tree, never real credentials."""
    principals = {}
    for admin in (True, False):
        user = await hass.auth.async_create_user(
            "Synthetic administrator" if admin else "Synthetic viewer",
            group_ids=[GROUP_ID_ADMIN] if admin else [],
        )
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
