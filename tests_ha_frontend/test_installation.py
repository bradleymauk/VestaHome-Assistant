"""Actual HA frontend/dependencies and HTTP/WS, with synthetic auth/board I/O."""

import asyncio
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import aiohttp
import pytest
from aiohttp import web
from homeassistant.components import http
from homeassistant.components.onboarding.const import STEPS
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.domain.message import LogicalMessage


@pytest.fixture
def closed_auth_responses():
    return []


@pytest.fixture
async def installation(hass, hass_storage, hass_access_token, closed_auth_responses):
    directory = Path(hass.config.config_dir).resolve()
    assert directory.is_relative_to(Path(__file__).parents[1] / "artifacts/ha-frontend-tests")
    hass_storage["onboarding"] = {"version": 4, "data": {"done": list(STEPS)}}
    config = {"http": {"server_host": "127.0.0.1", "server_port": 8123, "ip_ban_enabled": False}}
    make_server = http.make_server

    def ephemeral_server(instance, configuration, supervisor_unix_socket_path=None):
        # HA's public config requires port >=1. Substitute port zero only at the
        # test-owned server construction seam, never a reserve/close/rebind race.
        assert configuration["server_host"] == ["127.0.0.1"]
        assert supervisor_unix_socket_path is None
        return make_server(instance, {**configuration, "server_port": 0})

    # Source-IP discovery is unrelated to serving this disposable instance and
    # must not probe an interface, gateway or the developer's network.
    with (
        patch("homeassistant.components.http.async_get_source_ip", return_value="127.0.0.1"),
        patch("homeassistant.components.http.make_server", side_effect=ephemeral_server),
    ):
        assert await async_setup_component(hass, "frontend", config)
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
    await hass.async_block_till_done()
    server = hass.http._server
    assert server is not None and server.is_serving()
    assert len(server.sockets) == 1
    host, port = server.sockets[0].getsockname()
    assert host == "127.0.0.1" and port > 0
    async with aiohttp.ClientSession(
        trust_env=False,
        timeout=aiohttp.ClientTimeout(total=8),
    ) as client:
        yield client, f"http://127.0.0.1:{port}", hass_access_token, entry.entry_id
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    await hass.http.stop()
    await server.wait_closed()
    assert not server.is_serving()
    await hass.async_block_till_done()
    # Dispose after all test transports have drained: a late close frame can
    # otherwise rearm the upstream heartbeat again after test-body cleanup.
    for response in closed_auth_responses:
        assert response.closed
        if timer := response._heartbeat_cb:
            assert timer._callback.__self__ is response
            assert timer._callback.__func__ is web.WebSocketResponse._send_heartbeat
        response._cancel_heartbeat()


async def test_frontend_navigation_and_all_shipped_modules(installation):
    client, origin, _, _ = installation
    # Independent wire probe distinguishes HTTP parser/keepalive failures from
    # application routing. Only this fixture's owned listener can be contacted.
    reader, writer = await asyncio.open_connection("127.0.0.1", urlsplit(origin).port)
    try:
        writer.write(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        await writer.drain()
        wire = await asyncio.wait_for(reader.read(), 3)
        assert wire.startswith(b"HTTP/1.1 200"), repr(wire[:256])
    finally:
        writer.close()
        await writer.wait_closed()
    for path in ("/", "/vestahome", "/lovelace/default_view"):
        async with client.get(origin + path, allow_redirects=False) as response:
            assert response.status == 200
            assert "<html" in (await response.text()).lower()
    root = Path(__file__).parents[1] / "custom_components/vestahome/frontend"
    for asset in ("index.js", "editor.js", "session.js", "styles.js"):
        async with client.get(f"{origin}/vestahome-static/{asset}") as response:
            assert response.status == 200
            assert "javascript" in response.headers["Content-Type"]
            assert await response.read() == (root / asset).read_bytes()
    async with client.get(f"{origin}/vestahome-static/missing.js") as response:
        assert response.status == 404


async def test_actual_authenticated_ws_panel_and_current(installation):
    client, origin, token, entry_id = installation
    async with client.ws_connect(origin + "/api/websocket") as websocket:
        assert (await websocket.receive_json())["type"] == "auth_required"
        await websocket.send_json({"type": "auth", "access_token": token})
        assert (await websocket.receive_json())["type"] == "auth_ok"
        for identifier, command in enumerate(
            [
                {"type": "get_panels"},
                {"type": "vestahome/capabilities"},
                {"type": "vestahome/current", "entry_id": entry_id},
            ],
            1,
        ):
            await websocket.send_json({"id": identifier, **command})
            result = await websocket.receive_json()
            assert result["id"] == identifier and result["success"]
            assert "synthetic-board-key" not in str(result)
            assert "synthetic.invalid" not in str(result)
            if identifier == 1:
                assert result["result"]["vestahome"]["require_admin"]
            elif identifier == 2:
                assert result["result"]["boards"][0]["entry_id"] == entry_id


async def test_websocket_rejects_synthetic_invalid_token(hass, installation, closed_auth_responses):
    client, origin, _, _ = installation
    responses = closed_auth_responses
    prepare = web.WebSocketResponse.prepare

    async def track_response(response, request):
        if not any(response is previous for previous in responses):
            responses.append(response)
        return await prepare(response, request)

    # HA logs a reverse-DNS label for rejected logins even with IP bans off.
    # Replace that label lookup, not authentication or the deny-DNS policy.
    with (
        patch(
            "homeassistant.components.http.ban.gethostbyaddr",
            return_value=("synthetic-loopback", [], ["127.0.0.1"]),
        ) as lookup,
        patch.object(web.WebSocketResponse, "prepare", track_response),
    ):
        async with client.ws_connect(origin + "/api/websocket") as websocket:
            assert (await websocket.receive_json())["type"] == "auth_required"
            await websocket.send_json({"type": "auth", "access_token": "synthetic-invalid"})
            assert (await websocket.receive_json())["type"] == "auth_invalid"
            assert (await websocket.receive()).type in (
                aiohttp.WSMsgType.CLOSE,
                aiohttp.WSMsgType.CLOSED,
            )
        lookup.assert_called_once_with("127.0.0.1")
    await hass.async_block_till_done()
    assert len(responses) == 1
    response = responses[0]
    assert response.closed  # Never hide an open connection or unfinished auth.
    # aiohttp 3.14.4 can schedule a new heartbeat for a late close-frame callback
    # after _set_closed already cancelled timers. This exact upstream behavior is
    # reproduced below; dispose only this closed test-owned response, not arbitrary
    # loop handles. This is not unmodified-baseline lifecycle certification.
    # The installation owner disposes this after the server transports drain.


async def test_pinned_upstream_late_data_can_rearm_closed_heartbeat():
    response = web.WebSocketResponse(heartbeat=55)
    response._loop = asyncio.get_running_loop()
    response._set_closed()
    try:
        response._on_data_received()
        await asyncio.sleep(0)
        assert response.closed
        assert response._heartbeat_cb is not None
        assert not response._heartbeat_cb.cancelled()
    finally:
        response._cancel_heartbeat()


async def test_explicit_dashboard_resource_and_card_config_round_trip(installation):
    client, origin, token, entry_id = installation
    config = {
        "views": [
            {
                "title": "Synthetic board",
                "cards": [
                    {
                        "type": "custom:vestahome-board-card",
                        "entry_id": entry_id,
                        "finish": "Black",
                    }
                ],
            }
        ]
    }
    async with client.ws_connect(origin + "/api/websocket") as websocket:
        assert (await websocket.receive_json())["type"] == "auth_required"
        await websocket.send_json({"type": "auth", "access_token": token})
        assert (await websocket.receive_json())["type"] == "auth_ok"
        commands = [
            {"type": "lovelace/resources/list"},
            {
                "type": "lovelace/resources/create",
                "res_type": "module",
                "url": "/vestahome-static/index.js",
            },
            {"type": "lovelace/resources/list"},
            {"type": "lovelace/config/save", "config": config},
            {"type": "lovelace/config"},
        ]
        for identifier, command in enumerate(commands, 1):
            await websocket.send_json({"id": identifier, **command})
            reply = await websocket.receive_json()
            assert reply["id"] == identifier and reply["success"]
            if identifier == 1:
                # Integration setup must not silently alter dashboard resources.
                assert reply["result"] == []
            elif identifier == 3:
                assert len(reply["result"]) == 1
                resource = reply["result"][0]
                assert resource["url"] == "/vestahome-static/index.js"
                assert resource["type"] == "module"
            elif identifier == 5:
                assert reply["result"] == config
