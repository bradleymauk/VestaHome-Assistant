"""Actual HA test-environment admission before implementing config flow."""

import importlib.metadata
import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest
from homeassistant.helpers.storage import Store


def test_selected_ha_and_harness_versions():
    assert importlib.metadata.version("homeassistant") == "2026.10.1"
    assert importlib.metadata.version("pytest-homeassistant-custom-component") == "0.13.372"


async def test_hass_configuration_is_temporary_and_owned(hass, hass_config_dir):
    directory = Path(hass.config.config_dir).resolve()
    assert directory == Path(hass_config_dir).resolve()
    assert directory.is_relative_to(Path(__file__).resolve().parents[2] / "artifacts/ha-tests")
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
    # HA asserts that its own process made no socket attempts, even rejected
    # ones. Exercise actual guard effects in an isolated child, preserving that
    # independent harness assertion without mutating its error tracker.
    code = """
import json, socket, sys
sys.path.insert(0, sys.argv[1])
from tools.run_ha_tests import deny_network
sys.addaudithook(deny_network)
blocked = []
for name, operation in [('socket', lambda: socket.socket(socket.AF_INET, socket.SOCK_STREAM)),
                        ('dns', lambda: socket.getaddrinfo('synthetic.invalid', 7000))]:
    try:
        operation()
    except PermissionError:
        blocked.append(name)
first, second = socket.socketpair()
with first, second:
    pass
print(json.dumps(blocked))
"""
    child = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-W",
            "error",
            "-c",
            code,
            str(Path(__file__).resolve().parents[2]),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
        env={"PATH": "/usr/bin:/bin"},
    )
    assert json.loads(child.stdout) == ["socket", "dns"]


def test_file_logging_is_denied_before_creation(tmp_path):
    destination = tmp_path / "must-not-exist.log"
    with pytest.raises(PermissionError):
        logging.FileHandler(destination)
    assert not destination.exists()
