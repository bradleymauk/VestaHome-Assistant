"""Actual HA frontend/dependencies and HTTP/WS, with synthetic auth/board I/O."""

import asyncio
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web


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
    async with client.get(f"{origin}/vestahome-frontend-revision") as response:
        assert response.status == 200
        revision = await response.text()
    versioned = f"/vestahome-static/{revision}"
    async with client.get(f"{origin}/vestahome-static/index.js") as response:
        assert response.status == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert await response.text() == f'import "{versioned}/dashboard-card.js";\n'
    async with client.get(f"{origin}/vestahome-static/workspace-loader.js") as response:
        assert response.status == 200
        assert await response.read() == (root / "workspace-loader.js").read_bytes()
    for asset in (
        "index.js",
        "dashboard-card.js",
        "editor.js",
        "session.js",
        "styles.js",
        "shared-labels.js",
        "library-client.js",
        "library-names.js",
        "library-panel.js",
    ):
        async with client.get(f"{origin}{versioned}/{asset}") as response:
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
        assert_response_heartbeat_disposed(response)
        response._on_data_received()
        assert response._heartbeat_reset_handle is not None
        await asyncio.sleep(0)
        assert response.closed
        assert response._heartbeat_cb is not None
        assert not response._heartbeat_cb.cancelled()
        timer = response._heartbeat_cb
        assert timer._callback.__self__ is response
        assert timer._callback.__func__ is web.WebSocketResponse._send_heartbeat
        response._cancel_heartbeat()
        assert timer.cancelled()
        assert_response_heartbeat_disposed(response)
        response._cancel_heartbeat()
        await asyncio.sleep(0)
        assert_response_heartbeat_disposed(response)
    finally:
        response._cancel_heartbeat()


def assert_response_heartbeat_disposed(response):
    """Inspect only this synthetic response, never the event loop's timer heap."""
    assert response.closed
    assert response._heartbeat_cb is None
    assert response._heartbeat_reset_handle is None
    assert not response._need_heartbeat_reset
    assert response._pong_response_cb is None
    assert response._ping_task is None


async def test_pinned_upstream_close_cancels_existing_and_queued_heartbeat():
    response = web.WebSocketResponse(heartbeat=55)
    response._loop = asyncio.get_running_loop()
    try:
        response._reset_heartbeat()
        timer = response._heartbeat_cb
        assert timer is not None
        response._on_data_received()
        queued_reset = response._heartbeat_reset_handle
        assert queued_reset is not None
        response._set_closed()
        assert timer.cancelled()
        assert queued_reset.cancelled()
        assert_response_heartbeat_disposed(response)
        await asyncio.sleep(0)
        assert_response_heartbeat_disposed(response)
    finally:
        response._cancel_heartbeat()


async def test_pinned_upstream_late_data_without_heartbeat_stays_disposed():
    response = web.WebSocketResponse()
    response._loop = asyncio.get_running_loop()
    response._set_closed()
    try:
        response._on_data_received()
        await asyncio.sleep(0)
        assert_response_heartbeat_disposed(response)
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
