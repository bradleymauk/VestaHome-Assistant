"""Actual HA coordinator admission, scheduling and unload under synthetic reads."""

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.vestahome.const import POLL_INTERVAL_SECONDS
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import CannotConnect, InvalidAuth, LocalApiError

VERIFY = "custom_components.vestahome.coordinator.async_verify_connection"
DATA = {"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-private-key"}
BLANK = LogicalMessage.blank()
CHANGED = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))


@pytest.fixture
async def loaded(hass, request):
    entry = MockConfigEntry(
        domain="vestahome", data=DATA, pref_disable_polling=getattr(request, "param", None)
    )
    entry.add_to_hass(hass)
    # These tests isolate coordinator subscription ownership. Entity platform
    # subscription/teardown is exercised separately in test_entities.py.
    with (
        patch(VERIFY, return_value=BLANK),
        patch.object(hass.config_entries, "async_forward_entry_setups", new=AsyncMock()),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
    yield entry.runtime_data, entry
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)
    # The entry does not own the domain Library. Drain the fixture's real owner
    # before upstream HA teardown cancels its stop callback and executor work.
    owner = hass.data["vestahome_library"]
    await owner.async_stop(None)
    assert owner.service.state == "closed"
    assert owner._stop_task.done() and not owner._stop_task.cancelled()


async def test_unchanged_read_is_quiet_but_failure_and_recovery_notify(hass, loaded):
    coordinator, _ = loaded
    notify = Mock()
    unsubscribe = coordinator.async_add_listener(notify)
    with patch(VERIFY, side_effect=[BLANK, CannotConnect(), CannotConnect(), BLANK, CHANGED]):
        await coordinator.async_refresh()
        notify.assert_not_called()
        await coordinator.async_refresh()
        assert coordinator.data == BLANK
        assert not coordinator.last_update_success
        assert notify.call_count == 1
        await coordinator.async_refresh()
        assert notify.call_count == 1
        await coordinator.async_refresh()
        assert coordinator.last_update_success
        assert notify.call_count == 2
        await coordinator.async_refresh()
        assert coordinator.data == CHANGED
        assert notify.call_count == 3
    unsubscribe()


async def test_listener_driven_polling_stops_on_last_unsubscribe(hass, loaded):
    coordinator, _ = loaded
    with patch(VERIFY, return_value=BLANK) as read:
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=POLL_INTERVAL_SECONDS + 1)
        )
        await hass.async_block_till_done()
        read.assert_not_called()
        unsubscribe = coordinator.async_add_listener(Mock())
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=POLL_INTERVAL_SECONDS + 1)
        )
        await hass.async_block_till_done()
        assert read.await_count == 1
        unsubscribe()
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=POLL_INTERVAL_SECONDS + 1)
        )
        await hass.async_block_till_done()
        assert read.await_count == 1


@pytest.mark.parametrize("loaded", [True], indirect=True)
async def test_ha_polling_preference_disables_timers_not_manual_reads(hass, loaded):
    coordinator, _ = loaded
    unsubscribe = coordinator.async_add_listener(Mock())
    with patch(VERIFY, return_value=BLANK) as read:
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=POLL_INTERVAL_SECONDS + 1)
        )
        await hass.async_block_till_done()
        read.assert_not_called()
        await coordinator.async_request_refresh()
        assert read.await_count == 1
    unsubscribe()


async def test_manual_requests_are_batched_and_do_not_overlap(hass, loaded):
    coordinator, _ = loaded
    active = peak = calls = 0

    async def read(*args, product):
        nonlocal active, peak, calls
        active += 1
        peak = max(peak, active)
        calls += 1
        await asyncio.sleep(0)
        active -= 1
        return BLANK

    with patch(VERIFY, side_effect=read):
        await asyncio.gather(*(coordinator.async_request_refresh() for _ in range(10)))
        assert peak == 1
        # HA's debouncer may queue one trailing refresh, never ten requests.
        assert calls == 1


@pytest.mark.parametrize("failure", [CannotConnect(), LocalApiError(), InvalidAuth()])
async def test_failed_read_retains_state_and_only_safe_diagnostics(loaded, failure):
    coordinator, _ = loaded
    with patch(VERIFY, side_effect=failure):
        await coordinator.async_refresh()
    assert coordinator.data == BLANK
    assert not coordinator.last_update_success
    assert "synthetic" not in str(coordinator.last_exception)


async def test_unload_cancels_and_drains_active_read_before_dropping_runtime(hass, loaded):
    coordinator, entry = loaded
    started, released = asyncio.Event(), asyncio.Event()

    async def read(*args, product):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            released.set()

    notify = Mock()
    unsubscribe = coordinator.async_add_listener(notify)
    with patch(VERIFY, side_effect=read) as verify:
        refresh = asyncio.create_task(coordinator.async_refresh())
        await started.wait()
        assert await hass.config_entries.async_unload(entry.entry_id)
        await refresh
        assert released.is_set()
        assert entry.state is ConfigEntryState.NOT_LOADED
        assert not hasattr(entry, "runtime_data")
        assert coordinator.data == BLANK
        notify.assert_not_called()
        await coordinator.async_refresh()
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=POLL_INTERVAL_SECONDS + 1)
        )
        await hass.async_block_till_done()
        assert verify.await_count == 1
    unsubscribe()


async def test_shutdown_rejects_late_response_even_if_reader_swallows_cancellation(loaded):
    coordinator, _ = loaded
    started, cancelled, finish = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def read(*args, product):
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            await finish.wait()
        return CHANGED

    with patch(VERIFY, side_effect=read):
        refresh = asyncio.create_task(coordinator.async_refresh())
        await started.wait()
        shutdown = asyncio.create_task(coordinator.async_shutdown())
        await cancelled.wait()
        assert not shutdown.done()
        finish.set()
        await shutdown
        await refresh
    assert coordinator.data == BLANK
    await coordinator.async_shutdown()
