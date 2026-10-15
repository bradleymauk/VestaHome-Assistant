"""Entry load/unload with synthetic reads; no entities/background work yet."""

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError, ConfigEntryNotReady
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome import async_setup_entry, async_unload_entry
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import CannotConnect, InvalidAuth, LocalApiError

DATA = {"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-private-key"}
VERIFY = "custom_components.vestahome.connection.async_verify_connection"


async def test_entry_retains_logical_state_and_unload_releases_it(hass):
    entry = MockConfigEntry(domain="vestahome", data=DATA)
    with patch(VERIFY, return_value=LogicalMessage.blank()):
        assert await async_setup_entry(hass, entry)
    assert entry.runtime_data == LogicalMessage.blank()
    assert await async_unload_entry(hass, entry)
    assert entry.runtime_data is None


@pytest.mark.parametrize(
    "failure, expected",
    [
        (InvalidAuth(), ConfigEntryAuthFailed),
        (CannotConnect(), ConfigEntryNotReady),
        (LocalApiError(), ConfigEntryError),
    ],
)
async def test_failed_entry_read_maps_to_platform_failure_without_runtime_state(
    hass, failure, expected
):
    entry = MockConfigEntry(domain="vestahome", data=DATA)
    with patch(VERIFY, side_effect=failure):
        with pytest.raises(expected) as caught:
            await async_setup_entry(hass, entry)
    assert DATA["api_key"] not in str(caught.value)
    assert caught.value.__suppress_context__
    assert not hasattr(entry, "runtime_data")


async def test_cancelled_entry_read_remains_cancellation(hass):
    entry = MockConfigEntry(domain="vestahome", data=DATA)
    with patch(VERIFY, side_effect=asyncio.CancelledError()):
        with pytest.raises(asyncio.CancelledError):
            await async_setup_entry(hass, entry)
    assert not hasattr(entry, "runtime_data")
