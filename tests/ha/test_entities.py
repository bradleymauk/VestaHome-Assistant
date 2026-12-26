"""Actual HA entity platforms and services, with only synthetic read responses."""

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.vestahome import async_setup_entry, async_unload_entry
from custom_components.vestahome.const import CONF_PRODUCT, DOMAIN, POLL_INTERVAL_SECONDS
from custom_components.vestahome.coordinator import BoardCoordinator
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.errors import CannotConnect

VERIFY = "custom_components.vestahome.coordinator.async_verify_connection"
DATA = {"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-private-key"}
BLANK = LogicalMessage.blank()
CHANGED = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))


@pytest.fixture
async def loaded(hass, request):
    parameter = getattr(request, "param", None)
    product = parameter if isinstance(parameter, str) else None
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Test board",
        data=DATA if product is None else DATA | {CONF_PRODUCT: product},
        pref_disable_polling=parameter if product is None else None,
    )
    entry.add_to_hass(hass)
    with patch(VERIFY, return_value=NoteMessage.blank() if product == "Note" else BLANK) as read:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield entry, read
        if entry.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(entry.entry_id)
            await hass.async_block_till_done()


def entity_ids(hass, entry):
    registry = er.async_get(hass)
    return (
        registry.async_get_entity_id("binary_sensor", DOMAIN, f"{entry.entry_id}_connection"),
        registry.async_get_entity_id("button", DOMAIN, f"{entry.entry_id}_refresh"),
    )


async def press(hass, entity_id):
    await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: entity_id}, blocking=True)


async def test_registration_cached_state_identity_and_privacy(hass, loaded):
    entry, read = loaded
    connection, refresh = entity_ids(hass, entry)
    assert connection and refresh
    assert read.await_count == 1
    assert hass.states.get(connection).state == STATE_ON
    assert hass.states.get(refresh).state != STATE_UNAVAILABLE
    registry = er.async_get(hass)
    assert registry.async_get(connection).device_id == registry.async_get(refresh).device_id
    device = dr.async_get(hass).async_get(registry.async_get(connection).device_id)
    assert device is not None
    assert device.identifiers == {(DOMAIN, entry.entry_id)}
    assert device.name == "Test board"
    assert device.serial_number is None
    for entity_id in (connection, refresh):
        attributes = hass.states.get(entity_id).attributes
        assert not {"bits", "message", "origin", "api_key", "native_codes"} & attributes.keys()
        assert DATA["api_key"] not in str(attributes)
        assert DATA["origin"] not in str(attributes)


async def test_refresh_button_updates_cached_message_without_publishing(hass, loaded):
    entry, read = loaded
    connection, refresh = entity_ids(hass, entry)
    read.return_value = CHANGED
    await press(hass, refresh)
    assert read.await_count == 2
    assert entry.runtime_data.data == CHANGED
    assert hass.states.get(connection).state == STATE_ON
    assert "bits" not in hass.states.get(connection).attributes


async def test_failed_refresh_retains_message_and_allows_recovery(hass, loaded):
    entry, read = loaded
    connection, refresh = entity_ids(hass, entry)
    read.side_effect = CannotConnect()
    with pytest.raises(HomeAssistantError) as caught:
        await press(hass, refresh)
    assert caught.value.translation_key == "refresh_failed"
    assert DATA["api_key"] not in str(caught.value)
    assert hass.states.get(connection).state == STATE_OFF
    assert hass.states.get(refresh).state != STATE_UNAVAILABLE
    assert entry.runtime_data.data == BLANK
    read.side_effect = None
    read.return_value = CHANGED
    await entry.runtime_data.async_refresh()
    assert hass.states.get(connection).state == STATE_ON
    assert entry.runtime_data.data == CHANGED


@pytest.mark.parametrize("loaded", [True], indirect=True)
async def test_polling_disabled_still_allows_button_refresh(hass, loaded):
    entry, read = loaded
    _, refresh = entity_ids(hass, entry)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=POLL_INTERVAL_SECONDS + 1))
    await hass.async_block_till_done()
    assert read.await_count == 1
    await press(hass, refresh)
    assert read.await_count == 2


async def test_entities_subscribe_to_polling_and_unload_releases_everything(hass, loaded):
    entry, read = loaded
    coordinator = entry.runtime_data
    assert set(coordinator.async_contexts()) == {"connection", "refresh"}
    connection, refresh = entity_ids(hass, entry)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=POLL_INTERVAL_SECONDS + 1))
    await hass.async_block_till_done()
    assert read.await_count == 2
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert coordinator.closed
    assert not list(coordinator.async_contexts())
    for entity_id in (connection, refresh):
        state = hass.states.get(entity_id)
        assert state is None or state.state == STATE_UNAVAILABLE
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=POLL_INTERVAL_SECONDS * 2))
    await hass.async_block_till_done()
    assert read.await_count == 2


async def test_reload_preserves_registry_identity_and_releases_old_coordinator(hass, loaded):
    entry, _ = loaded
    old = entry.runtime_data
    identities = entity_ids(hass, entry)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entity_ids(hass, entry) == identities
    assert old.closed
    assert not list(old.async_contexts())
    assert entry.runtime_data is not old


async def test_failed_platform_unload_keeps_coordinator_owned(hass, loaded):
    entry, _ = loaded
    coordinator = entry.runtime_data
    with patch.object(hass.config_entries, "async_unload_platforms", return_value=False):
        assert not await async_unload_entry(hass, entry)
    assert entry.runtime_data is coordinator
    assert not coordinator.closed


@pytest.mark.parametrize("cancel", [False, True])
async def test_failed_or_cancelled_platform_setup_drains_runtime(hass, cancel):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, state=ConfigEntryState.SETUP_IN_PROGRESS)
    failure = asyncio.CancelledError() if cancel else RuntimeError("synthetic platform failure")
    created = []

    def create(*args, **kwargs):
        coordinator = BoardCoordinator(*args, **kwargs)
        created.append(coordinator)
        return coordinator

    with (
        patch(VERIFY, return_value=BLANK),
        patch.object(hass.config_entries, "async_forward_entry_setups", side_effect=failure),
        patch.object(
            hass.config_entries, "async_unload_platforms", new=AsyncMock(return_value=True)
        ),
        patch("custom_components.vestahome.coordinator.BoardCoordinator", side_effect=create),
    ):
        with pytest.raises(type(failure)):
            await async_setup_entry(hass, entry)
    assert len(created) == 1
    assert created[0].closed
    assert not list(created[0].async_contexts())
    assert entry.runtime_data is None
