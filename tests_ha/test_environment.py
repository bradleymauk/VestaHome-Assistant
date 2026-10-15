"""Actual HA test-environment admission before implementing config flow."""

import importlib.metadata
import logging
import socket
from pathlib import Path

import pytest
import pytest_socket
from homeassistant.helpers.storage import Store


def test_selected_ha_and_harness_versions():
    assert importlib.metadata.version("homeassistant") == "2026.10.1"
    assert importlib.metadata.version("pytest-homeassistant-custom-component") == "0.13.372"


async def test_hass_configuration_is_temporary_and_owned(hass, hass_config_dir):
    directory = Path(hass.config.config_dir).resolve()
    assert directory == Path(hass_config_dir).resolve()
    assert directory.is_relative_to(Path(__file__).resolve().parents[1] / "artifacts/ha-tests")
    await hass.async_block_till_done()


async def test_storage_is_mocked_in_memory(hass, hass_storage):
    store = Store(hass, 1, "vestahome_test")
    await store.async_save({"synthetic": True})
    assert await store.async_load() == {"synthetic": True}
    assert hass_storage["vestahome_test"]["data"] == {"synthetic": True}
    assert not Path(hass.config.path(".storage/vestahome_test")).exists()


async def test_event_subscription_detaches(hass):
    received = []
    unsubscribe = hass.bus.async_listen(
        "vestahome_test", lambda event: received.append(event.event_type)
    )
    hass.bus.async_fire("vestahome_test")
    await hass.async_block_till_done()
    assert received == ["vestahome_test"]
    unsubscribe()
    hass.bus.async_fire("vestahome_test")
    await hass.async_block_till_done()
    assert received == ["vestahome_test"]


def test_network_socket_and_dns_never_reach_a_server():
    # The HA harness deliberately warns before raising its socket-block error.
    # Assert both signals here; do not ignore network warnings globally.
    with pytest.warns(UserWarning, match=r"^A test tried to use socket\.socket\.$"):
        with pytest.raises(pytest_socket.SocketBlockedError):
            socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    with pytest.raises(PermissionError):
        socket.getaddrinfo("synthetic.invalid", 7000)


def test_file_logging_is_denied_before_creation(tmp_path):
    destination = tmp_path / "must-not-exist.log"
    with pytest.raises(PermissionError):
        logging.FileHandler(destination)
    assert not destination.exists()
