"""HA fixtures always use the harness's unique temporary config directory."""

import pytest


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir
