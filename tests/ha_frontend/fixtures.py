"""Single owner for disposable actual-HA HTTP/browser installation fixtures."""

from pathlib import Path
from unittest.mock import patch

import aiohttp
import pytest
from aiohttp import web
from homeassistant.components import http
from homeassistant.components.http.config import async_get_and_load_store
from homeassistant.components.onboarding.const import STEPS
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.domain.message import LogicalMessage


@pytest.fixture(autouse=True)
def disable_http_server():
    """Use real HA bind/start/stop only under explicit loopback test policies."""


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations, socket_enabled):
    """The audit hook still restricts sockets to test-owned numeric loopback ports."""


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir


@pytest.fixture
def closed_auth_responses():
    return []


@pytest.fixture
def frontend_themes():
    """Modules may opt into synthetic HA-managed themes, never user theme files."""
    return {}


@pytest.fixture
async def installation(
    hass, hass_storage, hass_access_token, hass_admin_user, closed_auth_responses, frontend_themes
):
    directory = Path(hass.config.config_dir).resolve()
    seed_token = await hass.auth.async_create_refresh_token(
        hass_admin_user, client_id="https://synthetic.invalid/"
    )
    hass.data["vestahome_browser_seed_principal"] = (hass_admin_user, seed_token)
    assert directory.is_relative_to(Path(__file__).parents[2] / "artifacts/ha-frontend-tests")
    hass_storage["onboarding"] = {"version": 4, "data": {"done": list(STEPS)}}
    config = {"http": {"server_host": "127.0.0.1", "server_port": 8123, "ip_ban_enabled": False}}
    config["frontend"] = {"themes": frontend_themes}
    make_server = http.make_server

    def ephemeral_server(instance, configuration, supervisor_unix_socket_path=None):
        # Public config rejects zero; substitute only at test server construction.
        assert configuration["server_host"] == ["127.0.0.1"]
        assert supervisor_unix_socket_path is None
        return make_server(instance, {**configuration, "server_port": 0})

    with (
        patch("homeassistant.components.http.async_get_source_ip", return_value="127.0.0.1"),
        patch("homeassistant.components.http.make_server", side_effect=ephemeral_server),
    ):
        assert await async_setup_component(hass, "frontend", config)
    # Normal HA bootstrap loads these core UI services independently of the
    # frontend dependency graph. Exercise their real commands, not WS stubs.
    for component in ("persistent_notification", "labs", "brands"):
        assert await async_setup_component(hass, component, config)
    entry = MockConfigEntry(
        domain="vestahome",
        title="Synthetic room",
        data={"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-board-key"},
        pref_disable_polling=True,
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vestahome.coordinator.async_verify_connection",
        return_value=LogicalMessage.blank(),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
    state, entries = await hass.data["vestahome_library"].service.async_history_metadata()
    assert state.revision == 0 and not entries
    await hass.async_block_till_done()
    # HA's general idle helper does not own this retained background worker.
    # Finish fixture setup observations before the first browser captures policy.
    observer = getattr(hass.data["vestahome_library"], "native_room_observer", None)
    if observer is not None and observer.task is not None:
        await observer.task
    await hass.async_block_till_done()
    server = hass.http._server
    assert server is not None and server.is_serving()
    assert len(server.sockets) == 1
    host, port = server.sockets[0].getsockname()
    assert host == "127.0.0.1" and port > 0
    # The fixture's explicit HTTP YAML becomes a pending trial in this HA
    # release. Confirm only that synthetic, memory-backed config before UI tests;
    # otherwise HA's own confirmation dialog correctly blocks every page.
    store = await async_get_and_load_store(hass)
    await store.async_promote_pending()
    assert store.pending is None
    async with aiohttp.ClientSession(
        trust_env=False, timeout=aiohttp.ClientTimeout(total=8)
    ) as client:
        yield client, f"http://127.0.0.1:{port}", hass_access_token, entry.entry_id
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    # This fixture owns the domain installation as well as its board entry.
    # Drain it before upstream fixture cleanup cancels background HA tasks.
    owner = hass.data["vestahome_library"]
    await owner.async_stop(None)
    assert owner.service.state == "closed"
    assert owner.error is None
    assert owner._stop_task.done() and not owner._stop_task.cancelled()
    hass.auth.async_remove_refresh_token(seed_token)
    await hass.http.stop()
    await server.wait_closed()
    assert not server.is_serving()
    await hass.async_block_till_done()
    # Pinned upstream late-close heartbeat defect: dispose only captured, closed
    # test-owned responses after transports drain. Never cancel arbitrary tasks.
    for response in closed_auth_responses:
        assert response.closed
        if timer := response._heartbeat_cb:
            assert timer._callback.__self__ is response
            assert timer._callback.__func__ is web.WebSocketResponse._send_heartbeat
        response._cancel_heartbeat()
