"""Package registration and metadata/refresh commands; no real server or board."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import CannotConnect
from custom_components.vestahome.frontend_setup import (
    STATIC_URL,
    WORKSPACE_LOADER_URL,
    async_register_frontend,
    async_schedule_frontend,
)
from custom_components.vestahome.websocket import CAPABILITIES_COMMAND, REFRESH_COMMAND
from tests.ha.ws_helpers import connection

VERIFY = "custom_components.vestahome.coordinator.async_verify_connection"


@pytest.fixture
async def loaded(hass):
    entry = MockConfigEntry(
        domain="vestahome",
        title="Synthetic room",
        data={"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-private-key"},
        pref_disable_polling=True,
    )
    entry.add_to_hass(hass)
    with patch(VERIFY, return_value=LogicalMessage.blank()):
        assert await hass.config_entries.async_setup(entry.entry_id)
    yield entry
    if entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entry.entry_id)


def test_schedule_does_not_start_a_server_or_register_twice():
    hass = SimpleNamespace(data={})
    with patch("custom_components.vestahome.frontend_setup.async_when_setup") as when:
        async_schedule_frontend(hass)
        async_schedule_frontend(hass)
    when.assert_called_once_with(hass, "frontend", async_register_frontend)


async def test_registration_serves_code_only_and_admin_panel():
    static = AsyncMock()
    hass = SimpleNamespace(
        data={"vestahome_frontend": {"registered": False}},
        http=SimpleNamespace(async_register_static_paths=static, register_view=Mock()),
        async_add_executor_job=AsyncMock(return_value="synthetic-revision"),
    )
    with patch(
        "custom_components.vestahome.frontend_setup.async_register_panel", new=AsyncMock()
    ) as panel:
        await async_register_frontend(hass, "frontend")
        await async_register_frontend(hass, "frontend")
    static.assert_awaited_once()
    assert hass.http.register_view.call_count == 2
    resource = static.call_args.args[0][0]
    assert resource.url_path == f"{STATIC_URL}/synthetic-revision"
    assert resource.path.endswith("frontend")
    assert not resource.cache_headers
    panel.assert_awaited_once_with(
        hass,
        frontend_url_path="vestahome",
        webcomponent_name="vestahome-workspace-loader",
        sidebar_title="VestaHome",
        sidebar_icon="mdi:alpha-v-box-outline",
        module_url=WORKSPACE_LOADER_URL,
        require_admin=True,
    )


async def test_capabilities_have_only_loaded_identity_and_logical_metadata(hass, loaded):
    client, replies = connection(hass)
    client.async_handle({"id": 1, "type": CAPABILITIES_COMMAND})
    result = replies[0]["result"]
    assert result["boards"] == [
        {
            "entry_id": loaded.entry_id,
            "name": "Synthetic room",
            "product": "Flagship",
            "publication_mode": "direct",
        }
    ]
    assert result["glyphs"]["a"] == "A"
    assert result["glyphs"]["°"] == "Degree"
    assert "native" not in str(result).lower()
    assert "synthetic-private-key" not in str(result)
    assert "synthetic.invalid" not in str(result)
    assert "ß" not in result["glyphs"]


@pytest.mark.parametrize("kind", [CAPABILITIES_COMMAND, REFRESH_COMMAND])
async def test_non_admin_cannot_get_metadata_or_refresh(hass, loaded, kind):
    client, replies = connection(hass, admin=False)
    with patch(VERIFY) as read:
        client.async_handle(
            {"id": 1, "type": kind, "entry_id": loaded.entry_id}
            if kind == REFRESH_COMMAND
            else {"id": 1, "type": kind}
        )
        await asyncio.wait_for(replies.received.wait(), 2)
    assert replies[0]["error"]["code"] == "unauthorized"
    read.assert_not_called()


@pytest.mark.parametrize("failure", [False, True])
async def test_explicit_refresh_uses_coordinator_and_retains_safe_failure(hass, loaded, failure):
    client, replies = connection(hass)
    with patch(
        VERIFY,
        side_effect=CannotConnect() if failure else None,
        return_value=LogicalMessage.blank(),
    ) as read:
        client.async_handle({"id": 1, "type": REFRESH_COMMAND, "entry_id": loaded.entry_id})
        await asyncio.wait_for(replies.received.wait(), 2)
    assert read.await_count == 1
    assert replies[0]["success"] is not failure
    if failure:
        assert replies[0]["error"]["code"] == "refresh_failed"
