"""Disposable frontend fixtures; never open an existing HA config directory."""

import pytest


@pytest.fixture(autouse=True)
def disable_http_server():
    """Override the upstream no-server stub only in this explicit HTTP suite.

    Actual HA bind/start/stop must run here under the owned-loopback audit.
    The ordinary tests_ha directory keeps the upstream stub and deny-all gate.
    """


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations, socket_enabled):
    """The audit hook still restricts sockets to this process's loopback ports."""


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir
