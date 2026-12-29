"""Entry load/unload with synthetic reads and coordinator ownership."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError, ConfigEntryNotReady
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome import async_setup_entry, async_unload_entry
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import CannotConnect, InvalidAuth, LocalApiError

DATA = {"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-private-key"}
VERIFY = "custom_components.vestahome.coordinator.async_verify_connection"


async def test_entry_retains_logical_state_and_unload_releases_it(hass):
    entry = MockConfigEntry(domain="vestahome", data=DATA, state=ConfigEntryState.SETUP_IN_PROGRESS)
    with (
        patch(VERIFY, return_value=LogicalMessage.blank()),
        patch.object(hass.config_entries, "async_forward_entry_setups", new=AsyncMock()),
    ):
        assert await async_setup_entry(hass, entry)
    assert entry.runtime_data.data == LogicalMessage.blank()
    with patch.object(hass.config_entries, "async_unload_platforms", return_value=True):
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
    entry = MockConfigEntry(domain="vestahome", data=DATA, state=ConfigEntryState.SETUP_IN_PROGRESS)
    with patch(VERIFY, side_effect=failure):
        with pytest.raises(expected) as caught:
            await async_setup_entry(hass, entry)
    assert DATA["api_key"] not in str(caught.value)
    assert not hasattr(entry, "runtime_data")


@pytest.mark.parametrize("product", ["Flagship", "Note"])
async def test_cancelled_entry_read_remains_cancellation(hass, product):
    entry = MockConfigEntry(
        domain="vestahome",
        data=DATA | {"product": product},
        state=ConfigEntryState.SETUP_IN_PROGRESS,
    )
    started = asyncio.Event()
    released = asyncio.Event()

    async def stalled(_hass, _draft, *, product):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            released.set()

    with patch(VERIFY, side_effect=stalled) as verify:
        task = asyncio.create_task(async_setup_entry(hass, entry))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert released.is_set()
    verify.assert_awaited_once()
    assert verify.await_args.kwargs == {"product": product}
    assert not hasattr(entry, "runtime_data")
