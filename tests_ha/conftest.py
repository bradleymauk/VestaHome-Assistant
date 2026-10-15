"""HA fixtures always use the harness's unique temporary config directory."""

import pytest


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Admit only the checked-out custom integration, never a real HA install."""


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir
